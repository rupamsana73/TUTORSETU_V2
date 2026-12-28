from unittest.mock import patch
from urllib.parse import urlparse

from django.core import mail
from django.db import IntegrityError
from django.test import override_settings
from rest_framework.test import APIClient

from .forms import StudentRegistrationForm
from .models import User
from .services import register_account
from .tests import BaseAccountsTest


class RegistrationRecoveryTests(BaseAccountsTest):
    email = "race@example.org"

    def data(self):
        return dict(email=self.email, full_name="Test Student", password1="strong9!X",
                    password2="strong9!X", board=self.board.pk, class_level=self.class_level.pk,
                    preferred_location=self.location.pk)

    def test_duplicate_between_validation_and_save(self):
        original = StudentRegistrationForm.is_valid
        def overlap(form):
            valid = original(form)
            self.make_user(self.email, "STUDENT")
            return valid
        with patch.object(StudentRegistrationForm, "is_valid", overlap):
            response = self.client.post("/register/student/", self.data())
        self.assertContains(response, "Unable to register")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(User.objects.filter(email=self.email).count(), 1)

    def test_profile_failure_rolls_back_account(self):
        with patch("accounts.services.create_profile_for_user", side_effect=IntegrityError("other")):
            with self.assertRaises(IntegrityError):
                register_account(lambda: self.make_user(self.email, "STUDENT"), self.data())
        self.assertFalse(User.objects.filter(email=self.email).exists())

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", EMAIL_HOST="")
    def test_missing_delivery_does_not_create_a_false_registration_failure(self):
        response = APIClient().post("/api/auth/register/", {
            "email": self.email, "role": "STUDENT", "full_name": "Student",
            "password": "strong9!X"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["data"]["verification_sent"])
        for address in [self.email, "unknown@example.org"]:
            self.assertContains(self.client.post("/forgot-password/", {"email": address}),
                                "temporarily unavailable")

    @override_settings(PUBLIC_ORIGIN="https://example.org")
    def test_reset_link_on_public_domain_works_once(self):
        user = self.make_user(self.email, "STUDENT")
        response = self.client.post("/forgot-password/", {"email": self.email})
        self.assertEqual(response.status_code, 302)
        url = next(line for line in mail.outbox[0].body.splitlines() if line.startswith("https://"))
        self.assertEqual(urlparse(url).netloc, "example.org")
        html, mime = mail.outbox[0].alternatives[0]
        self.assertEqual(mime, "text/html")
        self.assertIn(f'href="{url}"', html)
        self.assertIn("Reset Password", html)
        self.assertIn("15 minutes", html)
        path = urlparse(url).path
        target = self.client.get(path).url
        new = "Mango-Tree.9123"
        response = self.client.post(target, {"new_password1": new, "new_password2": new})
        self.assertRedirects(response, "/login/", fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new))
        self.assertEqual(len(mail.outbox), 2)
        alert = mail.outbox[1]
        self.assertEqual(alert.to, [user.email])
        self.assertIn("password was changed", alert.subject)
        self.assertNotIn(new, alert.body)
        self.assertNotIn(url, alert.body)
        self.assertContains(self.client.get(path), "invalid or has expired")


@override_settings(EMAIL_BACKEND="accounts.relay.EmailBackend",
                   PUBLIC_ORIGIN="https://tutorsetu-v2.vercel.app",
                   TUTORSETU_RELAY_TOKEN="fake")
class RelayTests(BaseAccountsTest):
    @patch("accounts.relay.requests.post")
    def test_account_links(self, post):
        from .services import send_verification_email
        post.return_value.status_code = 204
        user = self.make_user("test@example.org", "STUDENT")
        self.assertTrue(send_verification_email(None, user))
        self.client.post("/forgot-password/", {"email": user.email})
        self.assertEqual(post.call_count, 3)
        self.assertEqual(post.call_args_list[1].kwargs["json"], {"kind": "health"})
        for call, kind in zip(post.call_args_list[::2], ["verify", "reset"]):
            self.assertEqual(call.kwargs["json"]["kind"], kind)
            self.assertEqual(set(call.kwargs["json"]), {"kind", "path", "to"})
            self.assertFalse(call.kwargs["allow_redirects"])

    @patch("accounts.relay.requests.post")
    def test_reject_foreign_links_and_provider_failure(self, post):
        from .services import send_verification_email
        self.assertEqual(mail.send_mail("Verify your TutorSetu email", "https://example.org/",
                                        None, ["test@example.org"], fail_silently=True), 0)
        post.assert_not_called()
        post.return_value.status_code = 502
        user = self.make_user("test@example.org", "STUDENT")
        self.assertFalse(send_verification_email(None, user))
        for address in (user.email, "unknown@example.org"):
            self.assertContains(self.client.post("/forgot-password/", {"email": address}),
                                "temporarily unavailable")


class RecoveryTests(BaseAccountsTest):
    def test_expiry_including_already_open_form(self):
        from datetime import datetime, timedelta
        from .tokens import reset_token, email_verification_token
        user = self.make_user("expires@example.org", "STUDENT")
        now = datetime.now()
        with patch.object(reset_token, "_now", return_value=now):
            self.client.post("/forgot-password/", {"email": user.email})
        link = next(s for s in mail.outbox[0].body.splitlines() if s.startswith("http"))
        path = urlparse(link).path
        verify = email_verification_token.make_token(user)
        with patch.object(reset_token, "_now", return_value=now + timedelta(seconds=899)):
            target = self.client.get(path).url
            self.assertContains(self.client.get(target), "new_password1")
        later = now + timedelta(minutes=15)
        with patch.object(reset_token, "_now", return_value=later):
            new = "New-1234!Mango"
            result = self.client.post(target, {"new_password1": new, "new_password2": new})
            self.assertContains(result, "invalid or has expired")
            self.assertContains(self.client.get(path), "invalid or has expired")
        with patch.object(email_verification_token, "_now", return_value=later):
            self.assertTrue(email_verification_token.check_token(user, verify))
        user.refresh_from_db()
        self.assertFalse(user.check_password(new))
        self.assertEqual(len(mail.outbox), 1)

    def test_unknown_address_receives_same_redirect_and_no_email(self):
        self.assertRedirects(self.client.post("/forgot-password/", {"email": "unknown@example.org"}),
                             "/forgot-password/sent/", fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 0)

    def test_change_in_settings_survives_notification_failure(self):
        user = self.make_user("settings@example.org", "STUDENT")
        self.client.force_login(user)
        new = "New-1234!Mango"
        with patch("accounts.recovery.send_mail", side_effect=OSError) as send:
            result = self.client.post("/settings/change-password/", {
                "old_password": "Passw0rd!23", "new_password1": new, "new_password2": new})
        self.assertEqual(result.status_code, 302)
        send.assert_called_once()
        user.refresh_from_db()
        self.assertTrue(user.check_password(new))

@override_settings(PUBLIC_ORIGIN="https://example.org")
class DeviceRecoveryTests(BaseAccountsTest):
    def test_phone_reset_then_desktop_login(self):
        from django.test import Client
        user = self.make_user("mobile@example.org", "STUDENT")
        desktop = Client()
        desktop.force_login(user)
        self.client.post("/forgot-password/", {"email": user.email})
        path = urlparse(next(line for line in mail.outbox[0].body.splitlines()
                             if line.startswith("https://"))).path
        target = self.client.get(path).url
        password = "Oak-Mango!29187"
        result = self.client.post(target, {"new_password1": password, "new_password2": password},
                                  follow=True)
        self.assertContains(result, user.email)
        self.assertFalse(desktop.get("/login/").wsgi_request.user.is_authenticated)
        result = desktop.post("/login/", {"username": user.email, "password": password}, follow=True)
        self.assertEqual(result.request["PATH_INFO"], "/student/dashboard/")
        self.assertEqual(result.status_code, 200)
