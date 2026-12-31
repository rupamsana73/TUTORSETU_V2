#!/bin/sh
set -eu
export DJANGO_DEBUG=False DJANGO_CONSOLE_ONLY=1
case "${DEPLOY_MODE:-trial}" in
  trial)
    # No production credentials, mail delivery or public registration in a trial.
    work=$(mktemp -d)
    export DATABASE_URL="sqlite:///$work/test.sqlite3" DATABASE_MEDIA_ENABLED=True
    export DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(48))')"
    export DJANGO_ALLOWED_HOSTS=testserver DJANGO_CSRF_TRUSTED_ORIGINS=https://testserver PUBLIC_ORIGIN=https://testserver
    unset TUTOR_FILES_KEY TUTOR_FILES_URL BREVO_API_KEY TUTORSETU_RELAY_TOKEN SERVER_ALERT_EMAIL
    python manage.py migrate --noinput --verbosity 0
    python manage.py check_workflows --members-only
    rm -f "$work/test.sqlite3"
    rmdir "$work"
    exec python deploy/probe.py
    ;;
  production)
    : "${DATABASE_URL:?Missing production database}" "${DJANGO_SECRET_KEY:?Missing secret}" "${PUBLIC_ORIGIN:?Missing origin}"
    : "${TUTOR_FILES_URL:?Missing private storage}" "${TUTOR_FILES_KEY:?Missing storage credential}"
    : "${GOOGLE_CLIENT_ID:?Missing Google client}" "${BREVO_API_KEY:?Missing mail configuration}" "${DEFAULT_FROM_EMAIL:?Missing sender}"
    export DATABASE_MEDIA_ENABLED=True
    python manage.py check --deploy --fail-level WARNING
    python manage.py migrate --check
    exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --preload --workers 1 --threads 2 --timeout 60
    ;;
  *) exit 2 ;;
esac
