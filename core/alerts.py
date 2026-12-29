"""Minimal server error notifications. Never include exception or request data."""
import logging
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.utils.timezone import now

logger = logging.getLogger("tutorsetu")


def alert(test=False):
    try:
        if not test and not cache.add("ts-server-error-alert", True, timeout=900):
            return False
        if not settings.SERVER_ALERT_EMAIL or settings.EMAIL_BACKEND == "accounts.relay.EmailBackend":
            raise RuntimeError("Unsupported mail backend")
        kind = "TEST HTTP 500" if test else "HTTP 500"
        if send_mail(f"TutorSetu | {kind}", f"{kind} at {now().isoformat()}",
                     settings.DEFAULT_FROM_EMAIL, [settings.SERVER_ALERT_EMAIL]) == 1:
            return True
    except Exception:
        pass
    logger.error("Server alert delivery failed")
    return False
