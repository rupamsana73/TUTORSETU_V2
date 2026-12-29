"""Initialize once per Gunicorn master on the original Render free service."""
import subprocess
import sys


def on_starting(server):
    for command in ("collectstatic", "migrate"):
        subprocess.run([sys.executable, "manage.py", command, "--noinput"], check=True)

    # Opt-in release check, run before workers and outside their settings context.
    import os
    if os.getenv("RUN_MEMBER_SMOKE") == "1":
        try:
            result = subprocess.run(
                [sys.executable, "manage.py", "check_workflows", "--members-only"],
                timeout=90, capture_output=True, text=True,
            )
            server.log.info("Member rollback check: %s", "PASS" if result.returncode == 0 else "FAILED")
            if result.returncode:
                for line in result.stderr.splitlines():
                    if line.startswith("CommandError: Workflow failed at "):
                        server.log.error("%s", line[:145])
            recovery = subprocess.run(
                [sys.executable, "manage.py", "check_recovery"],
                timeout=90, capture_output=True, text=True,
            )
            server.log.info("Recovery drill: %s", recovery.stdout.strip() if recovery.returncode == 0 else "FAILED")
            test = subprocess.run(
                [sys.executable, "manage.py", "shell", "-c",
                 "from core.alerts import alert; raise SystemExit(0 if alert(test=True) else 1)"],
                timeout=25, capture_output=True,
            )
            server.log.info("Test alert: %s", "accepted" if test.returncode == 0 else "FAILED")
        except subprocess.TimeoutExpired:
            server.log.error("Release check timed out")
