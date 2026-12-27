"""Initialize once per Gunicorn master on the original Render free service."""
import subprocess
import sys


def on_starting(server):
    for command in ("collectstatic", "migrate"):
        subprocess.run([sys.executable, "manage.py", command, "--noinput"], check=True)

    # Temporary rollout checks. No test rows are committed or email sent by the workflow test.
    import os
    if os.environ.get("RENDER_SERVICE_ID") == "srv-dc3arugu01pc73e45ts0":
        for task in ("check_workflows", "invite_operator"):
            subprocess.run([sys.executable, "manage.py", task], check=False)
