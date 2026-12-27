"""Private, single-use setup for a platform administrator."""

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django_ratelimit.decorators import ratelimit

from core.utils import audit
from .models import User, UserRole



class InvitationToken(PasswordResetTokenGenerator):
    key_salt = "tutorsetu.platform_admin.invitation"

    def check_token(self, user, token):
        if (not user or user.role != UserRole.ADMIN or user.is_active or user.email_verified
                or user.is_account_blocked or user.has_usable_password()
                or not super().check_token(user, token)):
            return False
        return 0 <= self._num_seconds(self._now()) - int(token.split("-", 1)[0], 36) < 86400


invitation = InvitationToken()


def invite(email):
    """Called by the server operator only. Never upgrade an existing account."""
    email = email.strip().lower()
    validate_email(email)
    if not settings.PUBLIC_ORIGIN.startswith("https://"):
        raise ValueError("Configure an HTTPS public origin")
    with transaction.atomic():
        if User.objects.filter(email__iexact=email).exists():
            return "existing account unchanged"
        user = User.objects.create_user(email, role=UserRole.ADMIN, full_name="TutorSetu Admin",
                                        is_active=False, _allow_admin=True)
        code = invitation.make_token(user)
        url = settings.PUBLIC_ORIGIN + reverse("accounts:admin_setup")
        sent = send_mail(
            "Set up your TutorSetu administrator account",
            f"Open {url}\n\nUse this email address and your private setup code:\n{code}\n\n"
            "Set a unique password within 24 hours. Never share this code. "
            "Ignore this email if you did not request administrator access.",
            settings.DEFAULT_FROM_EMAIL, [email], fail_silently=False,
        )
        if sent != 1:
            raise RuntimeError("Invitation was not accepted")
        audit(None, "ADMIN_INVITED", target=f"user:{user.pk}")
    return "invitation accepted by email provider"


class SetupForm(SetPasswordForm):
    email = forms.EmailField()
    code = forms.CharField(max_length=100, widget=forms.PasswordInput(attrs={"autocomplete": "one-time-code"}))
    field_order = ["email", "code", "new_password1", "new_password2"]

    def clean(self):
        if not invitation.check_token(self.user, self.cleaned_data.get("code")):
            raise forms.ValidationError("The invitation is invalid or expired.")
        return super().clean()


@never_cache
@sensitive_post_parameters()
@ratelimit(key="ip", rate="10/h", method="POST", block=True)
def admin_setup(request):
    if request.method == "POST":
        with transaction.atomic():
            user = User.objects.select_for_update().filter(
                email=request.POST.get("email", "").strip().lower()[:254],
                role=UserRole.ADMIN, is_active=False, email_verified=False,
            ).first()
            form = SetupForm(user, request.POST)
            if form.is_valid():
                user = form.save(commit=False)
                user.is_active = user.email_verified = True
                user.save(update_fields=["password", "is_active", "email_verified"])
                audit(request, "ADMIN_ACTIVATED", target=f"user:{user.pk}", user=user)
                messages.success(request, "Administrator setup complete. Sign in to continue.")
                return redirect("accounts:login")
    else:
        form = SetupForm(None)
    return render(request, "accounts/admin_setup.html", {"form": form})
