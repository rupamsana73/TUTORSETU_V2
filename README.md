# TutorSetu

**Find the Right Tutor. Learn the Right Way.**

TutorSetu is a secure tutor marketplace connecting **students**, **parents** and **tutors** across Howrah, Kolkata and West Bengal. It supports both local/home tutoring and online tutoring, and is built as a production-grade SaaS-style platform — not a basic CRUD app.

---

## Features

### Students & Parents
- Search & filter tutors (subject, class, board, location, mode, fee, rating, verification, availability)
- Smart tutor matching with a score and human-readable reasons
- Save tutors, send enquiries, request demo classes
- Post public tutor requests that tutors can respond to
- Secure internal messaging, notifications, reviews (only after an accepted enquiry)
- Parents manage multiple children and their requirements

### Tutors
- Multi-step onboarding (basic info → education → teaching → location → fees → availability → documents)
- Document-based verification (identity / qualification / profile badges awarded by admins)
- Enquiry inbox with accept/reject/respond, tutor-request browsing & applications
- Availability planner, publish/unpublish toggle, students list

### Admin (`/admin/dashboard/`)
- Statistics dashboard with Chart.js (users, growth, enquiries, verification queue)
- User management (search, filter, activate/deactivate/suspend/ban, password reset by email — never plaintext)
- Verification queue (approve / reject with mandatory reason / request changes), private document viewing
- Marketplace oversight, content CRUD (subjects, classes, boards, locations)
- Review moderation, report handling, broadcast notifications, audit logs, settings

### Platform-wide
- REST API with OpenAPI/Swagger docs at `/api/docs/`
- Rate limiting everywhere it matters (login, registration, password reset, messaging, enquiries, reviews, uploads, API throttles)
- Security headers, CSRF, secure/HttpOnly/SameSite cookies, HSTS + HTTPS redirect in production
- Audit logging of every sensitive action with actor, target, IP and metadata

---

## Tech Stack

| Layer      | Technology |
|------------|------------|
| Backend    | Python 3, Django 5, Django REST Framework |
| Frontend   | HTML5, CSS3, JavaScript, Bootstrap 5, Chart.js |
| Database   | SQLite (dev) · PostgreSQL (prod, via `DATABASE_URL`) |
| Docs       | drf-spectacular (OpenAPI 3 / Swagger UI) |
| Filtering  | django-filter |
| Rate limit | django-ratelimit (views) + DRF throttling (API) |
| Serving    | Gunicorn + WhiteNoise |
| Config     | python-dotenv, dj-database-url |

---

## Architecture

```
tutorsetu/
├── config/          # settings, root urls, wsgi/asgi
├── core/            # homepage, taxonomy (subjects/classes/boards), audit log,
│                    # settings, security middleware, management dashboard (/admin/dashboard/)
├── accounts/        # custom User (roles + status), auth, RBAC decorators, middleware
├── locations/       # Location, TutorTeachingArea
├── tutors/          # TutorProfile, subjects/classes, availability, search & matching service
├── students/        # StudentProfile, dashboard
├── parents/         # ParentProfile, StudentChild
├── marketplace/     # Enquiry, TutorRequest, TutorApplication, SavedTutor
├── messaging/       # Conversation, ConversationParticipant, Message
├── notifications/   # Notification + notify() service
├── reviews/         # Review, ReviewReport, eligibility + rating services
├── verification/    # TutorVerification, VerificationDocument (private), badges
├── reports/         # User reporting (generic target)
├── api/             # DRF serializers, views, filters, throttles, exception envelope
├── templates/  static/  media/
└── requirements.txt  .env.example  render.yaml  README.md
```

Key design decisions:

- **Custom user model** (`accounts.User`) with `role` (`STUDENT|PARENT|TUTOR|ADMIN`) and `status` (`ACTIVE|INACTIVE|SUSPENDED|BANNED`). ADMIN can never be self-registered.
- **RBAC is enforced server-side** with `@role_required` decorators; object ownership is checked in every query (e.g. `get_object_or_404(Enquiry, pk=id, tutor=request.user.tutor_profile)`) — no IDOR.
- **Business logic lives in services** (`reviews/services.py`, `marketplace` + `tutors/services.py`, `notifications/services.py`), keeping views thin and the matching engine replaceable by an AI model later.
- **Rate limits are centralised** in `core/ratelimits.py` (env-overridable) and DRF `DEFAULT_THROTTLE_RATES` in settings — never hardcoded per view.

---

## Installation

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env         # then edit values
python manage.py migrate
```

## Environment Variables

See `.env.example`. Important ones:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Long random secret (required in production) |
| `DJANGO_DEBUG` | `True` dev / `False` production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hosts |
| `DATABASE_URL` | PostgreSQL URL; empty → SQLite |
| `EMAIL_HOST` / `EMAIL_PORT` / `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` / `EMAIL_USE_TLS` | SMTP |
| `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` | Seed admin credentials (never hardcoded) |
| `RATE_LIMIT_*`, `API_THROTTLE_*` | Optional rate-limit overrides |

## Database Setup

- **Development:** nothing to do — SQLite is used automatically.
- **Production:** set `DATABASE_URL=postgres://user:pass@host:5432/tutorsetu` and run `python manage.py migrate`.

## Running Locally

```bash
python manage.py runserver
# http://127.0.0.1:8000
```

## Creating an Admin

```bash
python manage.py createsuperuser
```

(Or use the seed command below — password comes from `SEED_ADMIN_PASSWORD`.)

## Seed Data (development only)

```bash
SEED_ADMIN_PASSWORD='choose-a-strong-dev-password' python manage.py seed_data
```

Creates: 1 admin (`admin@tutorsetu.local`), 2 students (`student1@example.com` / `Student@123`),
2 parents (`parent1@example.com` / `Parent@123`) and 20+ fictional tutors (`tutorN@example.com` / `Tutor@123`)
across Kolkata & Howrah. All data is fictional.

## Testing

```bash
python manage.py check
python manage.py test        # 64 automated tests
```

Coverage includes: authentication, RBAC, IDOR/object-permission bypass, tutor onboarding,
search & matching, enquiries/requests/applications (duplicate prevention), messaging access
control, review eligibility & dedupe, upload validation, XSS escaping, security headers,
web rate limiting actually triggering, API auth/permissions/throttling and the API error envelope.

## API Documentation

- Swagger UI: `/api/docs/`
- OpenAPI schema: `/api/schema/`

All protected endpoints require session authentication; errors use a consistent envelope:

```json
{ "success": false, "message": "Unable to process your request.", "errors": {} }
```

## Security & Rate Limiting

- Web login allows 5 attempts per email and 30 per server-visible IP every 15 minutes. The API uses the scoped `auth` throttle.
- Registration: 5 / hour / IP · Password reset: 5 / hour / IP (and the response never reveals whether an email exists)
- Messaging, enquiries, reviews, tutor applications, reports, uploads: scoped, env-configurable limits
- Generic auth error messages; no account-enumeration
- Upload validation: extension + MIME + size + Pillow content verification for images; executable/script/blocklisted uploads rejected
- Verification documents are stored under `private/` and only downloadable by admins via an audit-logged view — never publicly served
- Privacy: emails, phones, pincodes and coordinates are withheld from public pages and APIs
- `python manage.py check --deploy` passes with 0 security warnings in production configuration

## Deployment (Vercel, Render and Supabase)

1. Import the repository root on Vercel with framework Other. The static build
   shows a temporary launch page until RENDER_ORIGIN is set. Record the stable
   production hostname. The build only publishes static assets. Django renders
   dynamic HTML on Render through a same-origin rewrite.
2. Create a dedicated Supabase project. Disable the Data API if unused so the
   Django tables are not exposed through REST. Create two **private** Storage
   buckets named `tutorsetu-media` and `tutorsetu-private`. Enable S3 and get
   the S3 endpoint, region and server credentials. Never commit keys or put
   them in Vercel. The verification download view requires admin access.
3. Import render.yaml as a Render Blueprint. For DATABASE_URL use the Supabase
   session pooler URI on port 5432 with a URL-encoded password and sslmode=require.
   Set DJANGO_ALLOWED_HOSTS to the Vercel hostname without a scheme. Render's
   assigned hostname is added automatically. Set DJANGO_CSRF_TRUSTED_ORIGINS
   to the full HTTPS Vercel origin without a trailing slash. Supply the four S3
   values, a verified DEFAULT_FROM_EMAIL and a server-only BREVO_API_KEY.
   Review migrations before deploying. Builds run migrations on the configured DB.
4. Verify /healthz/ and / on Render. Set Vercel production RENDER_ORIGIN to
   the actual https://...onrender.com origin without a trailing slash and
   redeploy. Do not connect untrusted preview builds to production.
5. Test registration, email links, login, CSRF forms, private file permissions
   and persistence after a restart before opening registration to real users.
   Never seed demo accounts into production. Free instances may sleep.

## Future Roadmap

Payments (Razorpay/UPI), subscriptions & commissions, AI tutor matching, video classes,
calendar & Google Calendar sync, WhatsApp & push notifications, homework/assignments,
attendance & learning progress, referral system, React Native mobile app.
The models and service layer are designed for these to be added without rewrites;
payment models are intentionally not active in the MVP.

### Existing Render service

The original service uses the TUTORSETU_V2.wsgi alias with
`GUNICORN_CMD_ARGS=--config gunicorn_render.py --workers 1 --threads 3 --timeout 90`.
This runs static collection and migrations before serving. It uses
`DATABASE_MEDIA_ENABLED=True` to read legacy database uploads. New files go to
the private tutorsetu-uploads bucket when TUTOR_FILES_URL and TUTOR_FILES_KEY
are configured. Deploy supabase/functions/tutor-files with the SHA-256 hex
digest of the random 64-character hex key substituted for __TOKEN_DIGEST__.
The function authenticates the custom key itself. Never commit the key.
Keep the bucket private and retain the old database rows for legacy reads.

Set PUBLIC_ORIGIN to https://tutorsetu-v2.vercel.app. The production portfolio
function /api/tutorsetu-mail and Render share a sensitive TUTORSETU_RELAY_TOKEN.
The Brevo key stays on Vercel. Reset requests check provider access before
looking up accounts. A direct BREVO_API_KEY plus DEFAULT_FROM_EMAIL on Render
takes precedence if configured. GitHub Actions runs Django tests against a
disposable PostgreSQL instance and checks the production static build.
