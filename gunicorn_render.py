"""Initialize once per Gunicorn master on the original Render free service."""
import subprocess
import sys


def on_starting(server):
    for command in ("collectstatic", "migrate"):
        subprocess.run([sys.executable, "manage.py", command, "--noinput"], check=True)
