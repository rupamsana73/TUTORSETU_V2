"""Relay only fixed transaction types. Never forward arbitrary body text."""
import re

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

URL = "https://rupam-sana-portfolio.vercel.app/api/tutorsetu-mail"
ORIGIN = "https://tutorsetu-v2.vercel.app"
ROUTES = {
    "Verify your TutorSetu email": ("verify", "verify-email"),
    "Reset your TutorSetu password": ("reset", "reset-password"),
}


def payload(message):
    if len(message.to) != 1 or message.cc or message.bcc:
        raise ValueError("Expected one recipient")
    if message.subject.startswith("TutorSetu: "):
        return {"kind": "notice", "to": message.to[0]}
    if message.subject not in ROUTES:
        raise ValueError("Unsupported email")
    kind, route = ROUTES[message.subject]
    links = re.findall(
        r"^" + re.escape(ORIGIN) + r"(/" + route +
        r"/[A-Za-z0-9_-]{1,64}/[a-z0-9]{1,12}-[0-9a-f]{32}/)$",
        message.body, re.MULTILINE,
    )
    if len(links) != 1:
        raise ValueError("Expected one account link")
    return {"kind": kind, "to": message.to[0], "path": links[0]}


def deliver(data):
    try:
        response = requests.post(
            URL, json=data, headers={"x-tutorsetu-key": settings.TUTORSETU_RELAY_TOKEN},
            timeout=(5, 13), allow_redirects=False,
        )
    except requests.RequestException:
        raise OSError("Email service unavailable") from None
    if response.status_code != 204:
        raise OSError(f"Email service returned {response.status_code}")


class EmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            try:
                deliver(payload(message))
                sent += 1
            except (ValueError, OSError):
                if not self.fail_silently:
                    raise
        return sent


def provider_ready():
    try:
        deliver({"kind": "health"})
    except OSError:
        return False
    return True
