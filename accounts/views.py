"""Authentication & account views with mandatory rate limiting."""
import logging

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import LoginView, PasswordResetConfirmView, PasswordResetView
from django.db import transaction
from django.contrib.auth.views import INTERNAL_RESET_SESSION_TOKEN
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST
from django_ratelimit.core import get_usage
from django_ratelimit.decorators import ratelimit

from core.ratelimits import RATE_LIMITS
from core.utils import audit, get_client_ip

from .forms import (
    LoginForm, ParentRegistrationForm, StudentRegistrationForm, TutorRegistrationForm,
)
from .models import User, UserRole
from .recovery import RecoveryForm, notify_password_changed
from .tokens import reset_token
from .services import EmailAlreadyRegistered, mail_available, register_account, send_verification_email

logger = logging.getLogger("tutorsetu")


class RateLimitedLoginView(LoginView):
    form_class = LoginForm
    template_name = "accounts/login.html"

    def dispatch(self, request, *args, **kwargs):
        if request.method == "GET" and not request.user.is_authenticated:
            import re
            post_link = re.fullmatch(r"/posts/([1-9][0-9]{0,17})/", self.get_redirect_url())
            if post_link:
                request.session["shared_post"] = int(post_link.group(1))
        self.admin_login = self.get_redirect_url() == reverse("manage:dashboard")
        self.redirect_authenticated_user = (
            not self.admin_login or
            (request.user.is_authenticated and request.user.is_platform_admin)
        )
        return super().dispatch(request, *args, **kwargs)

    def get_success_url(self):
        if self.request.user.is_authenticated and self.request.user.is_platform_admin:
            return reverse("manage:dashboard")
        return reverse("core:home")

    def get_initial(self):
        initial = super().get_initial()
        if self.request.method == "GET":
            email = self.request.session.pop("reset_login_email", None)
            if email:
                initial["username"] = email
        return initial

    def post(self, request, *args, **kwargs):
        # Proxy addresses may represent many browsers. Cap total requests first,
        # then enforce the tighter limit across devices for each email.
        usage = get_usage(request, group="login.network", key="ip",
                          rate=RATE_LIMITS["login_network"], method="POST", increment=True)
        if not usage or not usage["should_limit"]:
            email = request.POST.get("username", "").strip().casefold()[:320]
            usage = get_usage(request, group="login.email", key=lambda group, req: email,
                              rate=RATE_LIMITS["login"], method="POST", increment=True)
        if usage and usage["should_limit"]:
            # Windows include their last second. Never run authentication when limited.
            wait = usage["time_left"] + 1 if usage["time_left"] >= 0 else 60
            response = render(request, "accounts/login_wait.html", {
                "wait_minutes": (wait + 59) // 60,
                "admin_login": self.admin_login,
            }, status=429)
            response["Retry-After"] = str(wait)
            return response
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.get_user()
        if user.is_account_blocked:
            messages.error(self.request, "This account is restricted. Contact support.")
            return redirect("accounts:login")
        if self.admin_login and not user.is_platform_admin:
            form.add_error(None, "This account cannot access that page. Please use another account.")
            return self.form_invalid(form)
        user.last_login_ip = get_client_ip(self.request)
        user.save(update_fields=["last_login_ip"])
        audit(self.request, "LOGIN", target=user.email, user=user)
        return super().form_valid(form)


@require_POST
def logout_view(request):
    """POST-only logout (prevents CSRF logout attacks)."""
    if request.user.is_authenticated:
        audit(request, "LOGOUT", target=request.user.email)
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("core:home")


@login_required
def post_login_redirect(request):
    return redirect("manage:dashboard" if request.user.is_platform_admin else "core:home")


REGISTRATION_FORMS = {
    "student": (StudentRegistrationForm, "accounts/register_student.html"),
    "parent": (ParentRegistrationForm, "accounts/register_parent.html"),
    "tutor": (TutorRegistrationForm, "accounts/register_tutor.html"),
}


def register_choice(request):
    return render(request, "accounts/register_choice.html")


@ratelimit(key="ip", rate=RATE_LIMITS["register"], method="POST", block=True)
def register(request, role):
    """Role-scoped registration. ADMIN registration is impossible here."""
    if role not in REGISTRATION_FORMS:
        return redirect("accounts:register")
    form_class, template = REGISTRATION_FORMS[role]
    if request.user.is_authenticated:
        return redirect(request.user.dashboard_url_name())
    if request.method == "POST":
        form = form_class(request.POST)
        if form.is_valid():
            try:
                user = register_account(form.save, form.cleaned_data)
            except EmailAlreadyRegistered:
                form.add_error("email", "Unable to register with this email address.")
                return render(request, template, {"form": form})
            audit(request, "REGISTER", target=user.email, user=user)
            email_sent = send_verification_email(request, user)
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            if email_sent:
                messages.success(
                    request,
                    "Welcome to TutorSetu! Please verify your email — a link was sent to your inbox.",
                )
            else:
                messages.error(
                    request,
                    "Your account was created but we could not send the verification email. Please request a fresh one or contact support.",
                )
            return redirect("core:home")
    else:
        form = form_class()
    return render(request, template, {"form": form})


@ratelimit(key="user_or_ip", rate=RATE_LIMITS["verify_email"], method="POST", block=True)
@login_required
def resend_verification(request):
    if request.user.email_verified:
        messages.info(request, "Your email is already verified.")
    else:
        if send_verification_email(request, request.user):
            messages.success(request, "Verification email sent. Please check your inbox.")
        else:
            messages.error(request, "We couldn't send your email. Please try again later.")
    return redirect(request.user.dashboard_url_name())


def verify_email(request, uidb64, token):
    from django.utils.encoding import force_str
    from django.utils.http import urlsafe_base64_decode

    from .tokens import email_verification_token

    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None
    if user and email_verification_token.check_token(user, token):
        if not user.email_verified:
            user.email_verified = True
            user.save(update_fields=["email_verified"])
            audit(request, "EMAIL_VERIFIED", target=user.email, user=user)
        messages.success(request, "Your email has been verified.")
    else:
        messages.error(request, "This verification link is invalid or has expired.")
    return redirect("accounts:login")


class RateLimitedPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset.html"
    form_class = RecoveryForm
    success_url = reverse_lazy("accounts:password_reset_done")

    @method_decorator(
        ratelimit(key="ip", rate=RATE_LIMITS["password_reset"], method="POST", block=True)
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        from django.conf import settings
        from .relay import provider_ready

        if not mail_available() or (
            settings.EMAIL_BACKEND == "accounts.relay.EmailBackend" and not provider_ready()
        ):
            form.add_error(None, "Email delivery is temporarily unavailable. Please try again later.")
            return self.form_invalid(form)
        return super().form_valid(form)


class RateLimitedPasswordResetConfirmView(PasswordResetConfirmView):
    token_generator = reset_token
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:login")

    def form_valid(self, form):
        # Serialize simultaneous submissions and recheck the token after locking.
        with transaction.atomic():
            current = User.objects.select_for_update().filter(pk=self.user.pk).first()
            token = self.request.session.get(INTERNAL_RESET_SESSION_TOKEN)
            if not self.token_generator.check_token(current, token):
                self.validlink = False
                return self.render_to_response(self.get_context_data())
            self.user = form.user = current
            response = super().form_valid(form)
        self.request.session["reset_login_email"] = current.email
        if current.is_platform_admin:
            response = redirect(reverse("accounts:login") + "?next=" + reverse("manage:dashboard"))
        notify_password_changed(current)
        messages.success(self.request, "Your password has been reset. Please log in.")
        return response


@login_required
def change_password(request):
    if request.method == "POST":
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            notify_password_changed(user)
            audit(request, "PASSWORD_CHANGED", target=user.email)
            messages.success(request, "Your password was changed.")
            return redirect("accounts:settings")
    else:
        form = PasswordChangeForm(request.user)
    return render(request, "accounts/change_password.html", {"form": form})


@login_required
def account_settings(request):
    return render(request, "accounts/settings.html")


@require_POST
@login_required
def deactivate_account(request):
    user = request.user
    if not user.check_password(request.POST.get("password", "")):
        messages.error(request, "Password confirmation failed. Account unchanged.")
        return redirect("accounts:settings")
    user.is_active = False
    user.save(update_fields=["is_active"])
    audit(request, "ACCOUNT_DEACTIVATED", target=user.email)
    logout(request)
    messages.info(request, "Your account has been deactivated.")
    return redirect("core:home")
