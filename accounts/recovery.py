"""Email delivery shared by self-service and staff-initiated recovery."""
import logging
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.forms import PasswordResetForm
from django.core.mail import send_mail

from .tokens import reset_token

logger = logging.getLogger("tutorsetu")


class RecoveryForm(PasswordResetForm):
    def save(self, **kwargs):
        if settings.PUBLIC_ORIGIN:
            kwargs.update(domain_override=urlsplit(settings.PUBLIC_ORIGIN).netloc, use_https=True)
        kwargs.update(
            token_generator=reset_token,
            email_template_name="accounts/emails/password_reset_email.html",
            html_email_template_name="accounts/emails/password_reset_button.html",
            subject_template_name="accounts/emails/password_reset_subject.txt",
        )
        return super().save(**kwargs)


def notify_password_changed(user):
    # Never turn a committed password update into a failed form submission.
    try:
        sent = send_mail(
            "TutorSetu: Your password was changed",
            "Your TutorSetu password has been changed.\n\n"
            "If you made this change, no action is needed. If you did not, "
            "open TutorSetu, choose Forgot password and secure your email account immediately. "
            "Never share your password or reset link.",
            settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False,
        )
        if sent == 1:
            return
    except Exception:
        pass
    logger.warning("Password change notification failed for user %s", user.pk)
