from unittest.mock import patch

from django.test import Client, override_settings

from .models import GoogleIdentity, User
from .tests import BaseAccountsTest


@override_settings(GOOGLE_CLIENT_ID="test.apps.googleusercontent.com")
class GoogleTests(BaseAccountsTest):
    def google(self, email="learner@gmail.com", page="/login/", popup=False, **extra):
        nonce = self.client.get(page).context["google_nonce"]
        claims = dict(sub="subject-1", name="Learner", email=email, email_verified=True, nonce=nonce)
        claims.update(extra)
        with patch("accounts.google_login.id_token.verify_oauth2_token", return_value=claims) as check:
            response = self.client.post("/auth/google/", {
                "credential": "sample", "nonce": nonce, "link": "yes" if page == "/settings/" else "",
            }, headers={"X-TutorSetu-Popup": "1"} if popup else {})
            self.assertEqual(check.call_args.kwargs["audience"], "test.apps.googleusercontent.com")
        return response

    def test_student_then_return(self):
        self.assertRedirects(self.google(), "/auth/google/choose/")
        url = "/auth/google/finish/student/"
        self.assertNotContains(self.client.get(url), 'name="password1"')
        response = self.client.post(url, dict(email="changed@gmail.com", full_name="Learner",
            role="ADMIN", class_level=self.class_level.pk, board=self.board.pk,
            preferred_location=self.location.pk))
        self.assertRedirects(response, "/student/dashboard/")
        u = User.objects.get()
        self.assertFalse(u.has_usable_password())
        self.assertTrue(u.email_verified and u.is_student)
        self.assertEqual(u.email, "learner@gmail.com")
        self.client.logout()
        self.assertRedirects(self.google(), "/student/dashboard/")

    def test_roles(self):
        for role, fields in [("parent", dict(location=self.location.pk)),
                             ("tutor", dict(gender="OTHER", city=self.location.pk, teaching_mode="ONLINE"))]:
            self.client.logout()
            self.google(email=role+"@gmail.com", sub=role)
            self.assertEqual(self.client.get("/auth/google/finish/admin/").status_code, 404)
            result = self.client.post("/auth/google/finish/"+role+"/", dict(full_name="User", **fields))
            self.assertRedirects(result, "/"+role+"/dashboard/")

    def test_link_requires_existing_session(self):
        user = self.make_user("learner@gmail.com", "STUDENT", email_verified=True)
        self.assertEqual(self.google().url, "/login/")
        self.assertFalse(GoogleIdentity.objects.exists())
        self.client.force_login(user)
        self.google(page="/settings/", email="other@gmail.com")
        self.assertFalse(GoogleIdentity.objects.exists())
        self.google(page="/settings/")
        self.assertTrue(GoogleIdentity.objects.filter(user=user).exists())
        self.client.logout()
        self.assertEqual(self.google().url, "/student/dashboard/")
        self.client.logout()
        user.status = "SUSPENDED"
        user.save()
        self.assertEqual(self.google().url, "/login/")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_no_admin_or_unverified(self):
        self.assertEqual(self.google(email_verified=False).url, "/login/")
        self.assertEqual(self.google(nonce="wrong").url, "/login/")
        self.assertEqual(self.google(email="third@example.com").url, "/login/")
        admin = User.objects.create_superuser("learner@gmail.com", "Passw0rd!23")
        GoogleIdentity.objects.create(user=admin, subject="subject-1")
        self.assertEqual(self.google().url, "/login/")
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False)
    def test_headers_and_csrf(self):
        for path in ("/login/", "/register/", "/register/tutor/", "/register/student/", "/register/parent/"):
            page = self.client.get(path)
            self.assertContains(page, "data-google-login")
            self.assertIn("https://accounts.google.com/gsi/client", page["Content-Security-Policy"])
            self.assertIn("no-store", page["Cache-Control"])
            self.assertEqual(page["Cross-Origin-Opener-Policy"], "same-origin-allow-popups")
        self.assertNotIn("accounts.google.com", self.client.get("/")["Content-Security-Policy"])
        self.assertEqual(Client(enforce_csrf_checks=True).post("/auth/google/", {}).status_code, 403)

    def test_invalid_and_reused_token(self):
        nonce = self.client.get("/login/").context["google_nonce"]
        with patch("accounts.google_login.id_token.verify_oauth2_token", side_effect=ValueError) as check:
            for _ in range(2):
                self.assertEqual(self.client.post("/auth/google/", {"credential":"invalid","nonce":nonce}).url,
                                 "/login/")
            self.assertEqual(check.call_count, 1)
        self.assertNotIn("google_signup", self.client.session)

    def test_direct_visit_and_popup_resume(self):
        with patch("accounts.google_login.id_token.verify_oauth2_token") as verify:
            for visit in (self.client.head, self.client.get):
                self.assertEqual(visit("/auth/google/?credential=ignored&next=/admin/").url, "/login/")
            verify.assert_not_called()
        self.assertEqual(self.google(popup=True).json(), {"location": "/auth/google/choose/"})
        self.assertRedirects(self.client.get("/auth/google/"), "/auth/google/choose/")
        self.assertEqual(self.client.put("/auth/google/").status_code, 405)

    def test_popup_login(self):
        user = self.make_user("learner@gmail.com", "STUDENT", email_verified=True)
        GoogleIdentity.objects.create(subject="subject-1", user=user)
        self.assertEqual(self.google(popup=True, email_verified=False).json(), {"location": "/login/"})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.google(popup=True).json(), {"location": "/student/dashboard/"})
        self.assertEqual(self.client.get("/auth/google/").url, "/student/dashboard/")
