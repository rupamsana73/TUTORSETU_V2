from unittest.mock import patch
from datetime import timedelta
from django.core import mail
from django.test import TestCase, override_settings
from .invitations import invite, invitation
from .models import User


@override_settings(PUBLIC_ORIGIN="https://example.org", RATELIMIT_ENABLE=False)
class InvitationTests(TestCase):
    email = "owner@example.org"

    def test_private_invitation(self):
        invite(self.email)
        user = User.objects.get(email=self.email)
        self.assertFalse(user.is_active or user.has_usable_password() or user.is_staff or user.is_superuser)
        self.assertContains(self.client.get("/admin-invite/"), "Activate administrator")
        code = mail.outbox[0].body.split("setup code:\n")[1].splitlines()[0]
        data = dict(email=self.email, code=code, new_password1="Test!PassWord492",
                    new_password2="Test!PassWord492")
        url = "/admin-invite/"
        self.assertContains(self.client.post(url, {**data, "email": "missing@example.org"}), "invalid")
        self.assertContains(self.client.post(url, {**data, "code": "wrong"}), "invalid")
        with patch.object(invitation, "_now", return_value=invitation._now()+timedelta(days=2)):
            self.assertContains(self.client.post(url, data), "invalid")
        self.assertRedirects(self.client.post(url, data), "/login/", fetch_redirect_response=False)
        self.assertContains(self.client.post(url, data), "invalid")
        self.assertTrue(self.client.login(email=self.email, password=data["new_password1"]))
        self.assertEqual(self.client.get("/admin/dashboard/").status_code, 200)

    def test_no_upgrade_or_undelivered_account(self):
        with patch("accounts.invitations.send_mail", return_value=0), self.assertRaises(RuntimeError):
            invite(self.email)
        self.assertFalse(User.objects.exists())
        User.objects.create_user(self.email)
        invite(self.email)
        self.assertFalse(User.objects.get(email=self.email).is_platform_admin)

    def test_browser_setup_preserves_origin_and_enforces_csrf(self):
        from django.test import Client
        invite(self.email)
        code = mail.outbox[0].body.split("setup code:\n")[1].splitlines()[0]
        path = "/admin-invite/"
        client = Client(enforce_csrf_checks=True)
        page = client.get(path, secure=True)
        self.assertEqual(page["Referrer-Policy"], "same-origin")
        self.assertIn("no-store", page["Cache-Control"])
        data = dict(email=self.email, code=code, new_password1="Test!PassWord492",
                    new_password2="Test!PassWord492")
        origin = "https://testserver"
        self.assertEqual(client.post(path, data, secure=True, HTTP_ORIGIN=origin).status_code, 403)
        data["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
        for untrusted in ("null", "https://other.example.org"):
            self.assertEqual(client.post(path, data, secure=True, HTTP_ORIGIN=untrusted).status_code, 403)
        self.assertFalse(User.objects.get(email=self.email).is_active)
        response = client.post(path, data, secure=True, HTTP_ORIGIN=origin)
        self.assertRedirects(response, "/login/", fetch_redirect_response=False)
        self.assertTrue(User.objects.get(email=self.email).is_active)

    def test_dashboard_login_switches_only_after_admin_authentication(self):
        student = User.objects.create_user("student@example.org", "StudentPass327!")
        admin = User.objects.create_user(self.email, "AdminPass729!", role="ADMIN", _allow_admin=True)
        login = "/login/?next=/admin/dashboard/"
        self.client.force_login(student)
        self.assertContains(self.client.get("/admin/dashboard/"), "Switch accounts", status_code=403)
        self.assertContains(self.client.get(login), "Signing in will switch accounts")
        for email, password in [(student.email, "StudentPass327!"), (admin.email, "incorrect")]:
            result = self.client.post(login, {"username": email, "password": password})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(self.client.session["_auth_user_id"], str(student.pk))
        result = self.client.post(login, {"username": admin.email, "password": "AdminPass729!"})
        self.assertRedirects(result, "/admin/dashboard/")
        self.assertEqual(self.client.session["_auth_user_id"], str(admin.pk))
        self.assertRedirects(self.client.get(login), "/admin/dashboard/")

    def test_admin_email_capitalization(self):
        User.objects.create_user(self.email, "AdminPass729!", role="ADMIN", _allow_admin=True)
        result = self.client.post("/login/?next=/admin/dashboard/", {
            "username": " Owner@Example.org ", "password": "AdminPass729!",
        })
        self.assertRedirects(result, "/admin/dashboard/")

    def test_admin_reset_returns_to_correct_login_and_requires_new_password(self):
        from urllib.parse import urlparse
        admin = User.objects.create_user(self.email, "OldAdmin729!", role="ADMIN", _allow_admin=True)
        self.client.post("/forgot-password/", {"email": self.email.upper()})
        path = urlparse(next(line for line in mail.outbox[0].body.splitlines()
                             if line.startswith("https://"))).path
        target = self.client.get(path).url
        new = "New-PassWord!639"
        result = self.client.post(target, {"new_password1": new, "new_password2": new})
        url = "/login/?next=/admin/dashboard/"
        self.assertEqual(result.url, url)
        self.assertContains(self.client.get(url), self.email)
        self.assertNotContains(self.client.get(url), self.email)
        self.assertContains(self.client.post(url, {"username": self.email, "password": "OldAdmin729!"}),
                            "Invalid email or password")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.client.post(url, {"username": self.email.upper(), "password": new}),
                             "/admin/dashboard/")
        self.assertEqual(self.client.session["_auth_user_id"], str(admin.pk))

    def test_common_login_routes_admin_without_public_admin_links(self):
        for url in ("/login/", "/login/?next=/admin/dashboard/"):
            response = self.client.get(url)
            self.assertContains(response, "Welcome back")
            self.assertNotContains(response, "Administrator login")
            self.assertNotContains(response, "/admin/dashboard/")
        User.objects.create_user(self.email, "AdminPass729!", role="ADMIN", _allow_admin=True)
        result = self.client.post("/login/", {"username": self.email, "password": "AdminPass729!"})
        self.assertRedirects(result, "/admin/dashboard/")

    @override_settings(DEBUG=False)
    def test_builtin_django_admin_is_not_mounted(self):
        staff = User.objects.create_superuser("staff@example.org", "AdminPass729!")
        for signed_in in (False, True):
            if signed_in:
                self.client.force_login(staff)
            for path in ("/admin", "/admin/", "/admin/login/", "/admin/login/?next=/admin/",
                         "/admin/accounts/user/", "/admin/logout/"):
                with self.subTest(path=path, signed_in=signed_in):
                    response = self.client.get(path)
                    self.assertContains(response, "Page not found", status_code=404)
                    self.assertNotContains(response, "Django administration", status_code=404)
        self.assertNotContains(self.client.get("/admin/dashboard/"), "Django Admin")
