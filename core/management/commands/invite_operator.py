"""Send a single operator invitation using a server-provided address."""
import os
import re

from django.core.management.base import BaseCommand, CommandError
from accounts.invitations import invite


class Command(BaseCommand):
    def handle(self, **options):
        email = os.environ.get("TUTORSETU_INVITE_EMAIL", "")
        if not email:
            raise CommandError("Missing invitation address")
        try:
            result = invite(email)
        except Exception as exc:
            # Avoid logging the request body, invitation code or recipient.
            blocked = re.search(r"unrecognised IP address ([0-9.]+)", str(exc))
            detail = f"blocked outbound IP {blocked[1]}" if blocked else type(exc).__name__
            raise CommandError("Operator invitation failed: " + detail) from None
        self.stdout.write("Operator setup: " + result)
