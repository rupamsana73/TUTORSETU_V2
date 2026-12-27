"""Token generators for email verification."""
from django.contrib.auth.tokens import PasswordResetTokenGenerator


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    def _make_hash_value(self, user, timestamp):
        return f"{user.pk}{timestamp}{user.email_verified}{user.email}"


email_verification_token = EmailVerificationTokenGenerator()


class ResetTokenGenerator(PasswordResetTokenGenerator):
    """Shorten password recovery without shortening email verification."""
    def check_token(self, user, token):
        if not super().check_token(user, token) or not user.is_active:
            return False
        issued = int(token.split("-", 1)[0], 36)
        return 0 <= self._num_seconds(self._now()) - issued < 15 * 60


reset_token = ResetTokenGenerator()
