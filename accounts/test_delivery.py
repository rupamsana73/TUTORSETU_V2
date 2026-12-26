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
        path = urlparse(url).path
        target = self.client.get(path).url
        new = "Mango-Tree.9123"
        response = self.client.post(target, {"new_password1": new, "new_password2": new})
        self.assertRedirects(response, "/login/", fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new))
        self.assertContains(self.client.get(path), "invalid or has expired")
