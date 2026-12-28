"""Google Identity Services popup. Only the verified subject identifies an account."""
import secrets
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from django_ratelimit.decorators import ratelimit
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from core.utils import audit
from .models import GoogleIdentity, User, PUBLIC_REGISTRATION_ROLES
from .services import register_account, EmailAlreadyRegistered
from .views import REGISTRATION_FORMS


def eligible(user):
    return (user.is_active and not user.is_account_blocked and not user.is_staff
            and not user.is_superuser and user.role in PUBLIC_REGISTRATION_ROLES)


def button_context(request):
    if not settings.GOOGLE_CLIENT_ID or not getattr(request, "resolver_match", None):
        return {}
    page = request.resolver_match.view_name
    if request.user.is_authenticated:
        if page != "accounts:settings" or not eligible(request.user) or hasattr(request.user, "google_identity"):
            return {}
    elif page not in ("accounts:login", "accounts:register", "accounts:register_role"):
        return {}
    nonce = secrets.token_urlsafe(32)
    now = int(time.time())
    recent = {k: v for k, v in request.session.get("google_nonces", {}).items() if v > now}
    request.session["google_nonces"] = dict(list(recent.items())[-4:] + [(nonce, now + 600)])
    request.google_popup = True
    return {"google_client": settings.GOOGLE_CLIENT_ID, "google_nonce": nonce}


def fail(request, text):
    messages.error(request, text)
    return redirect("accounts:settings" if request.user.is_authenticated else "accounts:login")


class GoogleRequest(Request):
    def __call__(self, *args, **kwargs):
        kwargs["timeout"] = 6
        return super().__call__(*args, **kwargs)


def sign_in(request, user, target):
    request.session.pop("google_signup", None)
    request.session.pop("google_nonces", None)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    audit(request, "GOOGLE_LOGIN", target=user.email, user=user)
    if target.startswith("/") and not target.startswith("//") and not target.startswith("/admin") and url_has_allowed_host_and_scheme(
            target, allowed_hosts=set(), require_https=True):
        return redirect(target)
    return redirect(user.dashboard_url_name())


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_post_parameters("credential")
@ratelimit(key="ip", rate="30/15m", method="POST", block=True)
def authenticate(request):
    if not settings.GOOGLE_CLIENT_ID:
        raise Http404
    # A browser revisit can resume a verified session, never submit credentials.
    if request.method != "POST":
        if request.user.is_authenticated:
            return redirect(request.user.dashboard_url_name())
        if request.session.get("google_signup", {}).get("until", 0) > time.time():
            return redirect("accounts:google_choose")
        return redirect("accounts:login")

    response = _verify_popup(request)
    if request.headers.get("X-TutorSetu-Popup") == "1":
        return JsonResponse({"location": response.url})
    return response


@sensitive_post_parameters("credential")
def _verify_popup(request):
    token = request.POST.get("credential", "")
    nonce = request.POST.get("nonce", "")
    nonces = request.session.get("google_nonces", {})
    expiry = nonces.pop(nonce, 0)
    request.session["google_nonces"] = nonces
    error = "Google sign-in could not be verified. Please try again."
    if expiry <= time.time() or not token or len(token) > 8192:
        return fail(request, error)
    try:
        claims = id_token.verify_oauth2_token(token, GoogleRequest(), audience=settings.GOOGLE_CLIENT_ID)
        if claims.get("nonce") != nonce or claims.get("email_verified") is not True:
            return fail(request, error)
        subject = claims.get("sub")
        email = claims["email"].strip().lower()
        validate_email(email)
        if not isinstance(subject, str) or not 1 <= len(subject) <= 255 or len(email) > 254:
            return fail(request, error)
        if not (email.endswith("@gmail.com") or claims.get("hd")):
            return fail(request, "Use a Gmail or Google Workspace account, or sign in with your password.")
    except (GoogleAuthError, ValueError, TypeError, KeyError, ValidationError, AttributeError):
        return fail(request, error)
    if request.user.is_authenticated:
        user = request.user
        if (request.POST.get("link") != "yes" or not eligible(user)
                or user.email.lower() != email or not user.email_verified):
            return fail(request, "Verify your TutorSetu email first and use the same Google address.")
        try:
            with transaction.atomic():
                GoogleIdentity.objects.create(subject=subject, user=user)
        except IntegrityError:
            return fail(request, "This account is already linked.")
        messages.success(request, "Google sign-in is connected.")
        return redirect("accounts:settings")
    target = request.POST.get("next", "")[:512]
    identity = GoogleIdentity.objects.select_related("user").filter(subject=subject).first()
    if identity:
        user = identity.user
        if not eligible(user) or user.email.lower() != email or not user.email_verified:
            return fail(request, "Please use your TutorSetu password or contact support.")
        return sign_in(request, user, target)
    if User.objects.filter(email__iexact=email).exists():
        return fail(request, "Use your existing password first. Eligible members can connect Google in Account Settings.")
    request.session.cycle_key()
    request.session["google_signup"] = {
        "email": email, "subject": subject, "name": str(claims.get("name", ""))[:150],
        "until": int(time.time()) + 600, "next": target,
    }
    role = request.POST.get("role", "")
    if role in REGISTRATION_FORMS:
        return redirect("accounts:google_finish", role=role)
    return redirect("accounts:google_choose")


@never_cache
@ratelimit(key="ip", rate="10/h", method="POST", block=True)
def finish(request, role=None):
    if request.user.is_authenticated:
        return redirect(request.user.dashboard_url_name())
    pending = request.session.get("google_signup")
    if not settings.GOOGLE_CLIENT_ID or not pending or pending["until"] <= time.time():
        request.session.pop("google_signup", None)
        return fail(request, "Please start Google sign-in again.")
    if role is None:
        return render(request, "accounts/google_choose.html", {"email": pending["email"]})
    if role not in REGISTRATION_FORMS:
        raise Http404
    form_class, template = REGISTRATION_FORMS[role]
    form = form_class(request.POST if request.method == "POST" else None,
                      initial={"email": pending["email"], "full_name": pending["name"]})
    form.fields["email"].disabled = True
    del form.fields["password1"], form.fields["password2"]
    if request.method == "POST" and form.is_valid():
        def save_user():
            user = form.instance
            user.role = form.role
            user.email = pending["email"]
            user.email_verified = True
            user.community_visible = form.cleaned_data.get("join_community")
            user.set_unusable_password()
            user.save()
            return user

        try:
            with transaction.atomic():
                user = register_account(save_user, form.cleaned_data)
                GoogleIdentity.objects.create(user=user, subject=pending["subject"])
        except (IntegrityError, EmailAlreadyRegistered):
            request.session.pop("google_signup", None)
            return fail(request, "Unable to create this account. Please sign in again.")
        return sign_in(request, user, pending["next"])
    return render(request, template, {"form": form, "google_role": role.title()})
