"""Initialize once per Gunicorn master on the original Render free service."""
import subprocess
import sys


def on_starting(server):
    for command in ("collectstatic", "migrate"):
        subprocess.run([sys.executable, "manage.py", command, "--noinput"], check=True)
    # One-off cleanup restricted to this deployment's disposable delivery check.
    import os
    if os.environ.get("RENDER_SERVICE_ID") == "srv-dc3arugu01pc73e45ts0":
        subprocess.run([sys.executable, "manage.py", "shell", "-c", """
from accounts.models import User
from django.db import transaction
from datetime import datetime
with transaction.atomic():
    person = User.objects.select_for_update().filter(
        pk=5, full_name="TutorSetu Delivery Check e47b07d8bd",
        date_joined=datetime.fromisoformat("2026-12-27T02:23:26.414781+00:00"),
        role="STUDENT", is_staff=False, is_superuser=False,
        last_login__isnull=True, email_verified=False,
    ).first()
    if person:
        _, counts = person.delete()
        if counts != {"accounts.User": 1, "students.StudentProfile": 1}:
            raise RuntimeError("Unexpected related data, rolling back delivery check cleanup")
        print("Removed disposable delivery check profile and user")
"""], check=False)
