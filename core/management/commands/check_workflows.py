"""Run production-compatible Django requests inside an always-rolled-back transaction."""
from secrets import token_hex, token_urlsafe
from urllib.parse import urlsplit

from django.conf import settings
from django.core import mail
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test import Client, override_settings

from accounts.models import User
from core.models import Board, ClassLevel, Subject, SubjectCategory
from locations.models import Location
from marketplace.models import TutorRequest, TutorApplication
from messaging.models import Conversation
from tutors.models import TutorProfile


def require(result, step):
    if not result:
        raise CommandError(f"Workflow failed at {step}")


def run_checks(members_only=False):
    origin = settings.PUBLIC_ORIGIN or "https://testserver"
    host = urlsplit(origin).netloc
    label = token_hex(8)
    password = token_urlsafe(32)

    def browser():
        return Client(enforce_csrf_checks=True, HTTP_HOST=host, HTTP_ORIGIN=origin)

    def page(client, path, status=200):
        response = client.get(path, secure=True)
        require(response.status_code == status, f"GET {path.split('?')[0]} {response.status_code}")
        return response.content

    def submit(client, path, data):
        response = client.post(path, data, secure=True,
                               HTTP_X_CSRFTOKEN=client.cookies[settings.CSRF_COOKIE_NAME].value)
        require(response.status_code == 302, f"POST {path} {response.status_code}")
        return response.url

    with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                           RATELIMIT_ENABLE=False), transaction.atomic():
        try:
            city = Location.objects.create(city="Check", area=label)
            level = ClassLevel.objects.create(name=label)
            board = Board.objects.create(name=label)
            subject = Subject.objects.create(name=label, category=SubjectCategory.objects.create(name=label))

            def signup(role, **extra):
                client = browser()
                email = f"{role}-{label}@example.invalid"
                path = f"/register/{role}/"
                page(client, path)
                target = submit(client, path, dict(email=email, password1=password, password2=password,
                                                   full_name=role+" "+label, **extra))
                page(client, target)
                msg = mail.outbox[-1]
                require(msg.to == [email], "activation recipient")
                link = next(line for line in msg.body.splitlines() if "/verify-email/" in line)
                path = urlsplit(link).path
                require(client.get(path, secure=True).status_code == 302, "email confirmation")
                user = User.objects.get(email=email, email_verified=True)
                return client, user

            tutor, teacher = signup("tutor", gender="OTHER", teaching_mode="ONLINE", city=city.pk)
            student, learner = signup("student", board=board.pk, class_level=level.pk,
                                      preferred_location=city.pk)
            profile = teacher.tutor_profile
            require(not profile.is_published, "draft visibility")
            steps = [
                dict(full_name=teacher.full_name, about="I teach mathematics.", gender="OTHER"),
                dict(highest_qualification="BSc", institution="Test institution"),
                dict(experience_years=2, teaching_mode="ONLINE", subjects=[subject.pk], classes=[level.pk]),
                dict(city=city.pk, teaching_radius_km=5),
                dict(hourly_fee=400),
            ]
            for i, data in enumerate(steps, 1):
                submit(tutor, f"/tutor/onboarding/{i}/", data)
            submit(tutor, "/tutor/profile/publish/", {})
            require(TutorProfile.objects.public().filter(pk=profile.pk).exists(), "publish")
            page(student, f"/tutors/{profile.slug}/")
            submit(student, "/student/requests/new/", dict(title="Mathematics "+label,
                   description="Weekend tutoring", mode="ONLINE", subject=subject.pk, budget=400))
            posting = TutorRequest.objects.get(poster=learner)
            path = f"/requests/{posting.pk}/"
            require(learner.full_name.encode() not in page(browser(), path), "poster privacy")
            submit(tutor, path+"apply/", {"message": "Available", "proposed_fee": 400})
            app = TutorApplication.objects.get(request=posting, tutor=profile)
            decision = f"/applications/{app.pk}/respond/"
            submit(student, decision, {"action": "SHORTLISTED"})
            require(b'ACCEPTED' in page(student, path), "shortlist actions")
            submit(student, decision, {"action": "ACCEPTED"})
            app.refresh_from_db()
            posting.refresh_from_db()
            require(app.status == "ACCEPTED" and posting.status == "CLOSED", "accept")
            chat = Conversation.objects.get(participants=teacher)
            require(chat.is_participant(learner), "chat participants")
            thread = f"/messages/{chat.pk}/"
            for sender, recipient, body in ((tutor, student, "First "+label), (student, tutor, "Reply "+label)):
                submit(sender, thread+"send/", {"body": body})
                require(body.encode() in page(recipient, thread+"?fragment=messages"), "chat update")
            paths = []
            if not members_only:
                admin = browser()
                operator = User.objects.create_user("operator-"+label+"@example.invalid", password,
                            role="ADMIN", _allow_admin=True, email_verified=True)
                require(admin.login(email=operator.email, password=password), "admin login")
                paths = ["dashboard", "users", "tutors", "verifications", "enquiries", "requests",
                         "applications", "reviews", "reports", "notifications", "audit-logs", "settings",
                         f"users/detail/{teacher.pk}", "users/STUDENT", "users/TUTOR", "users/PARENT"]
                for kind in ("subjects", "categories", "locations", "classes", "boards"):
                    paths.extend([f"content/{kind}", f"content/{kind}/new"])
                for item in paths:
                    page(admin, f"/admin/{item}/")
        finally:
            transaction.set_rollback(True)
    require(not User.objects.filter(email__in=[teacher.email, learner.email]).exists(), "rollback")
    return f"PASS signup, publish, request, acceptance, two-way chat, {len(paths)} admin pages, rollback"


class Command(BaseCommand):
    help = "Validate TutorSetu workflows without committing records or sending email."

    def add_arguments(self, parser):
        parser.add_argument("--members-only", action="store_true")

    def handle(self, *args, **options):
        self.stdout.write(run_checks(members_only=options["members_only"]))
