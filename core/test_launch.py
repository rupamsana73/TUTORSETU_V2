from django.core import mail
from django.test import TestCase, override_settings
from accounts.models import User
from .alerts import alert
from .models import FeedPost
from messaging.models import Conversation


class LaunchTests(TestCase):
    def test_pending_member(self):
        pending = User.objects.create_user("pending@example.invalid", role="STUDENT")
        tutor = User.objects.create_user("teacher@example.invalid", role="TUTOR", email_verified=True)
        self.client.force_login(pending)
        self.assertContains(self.client.get("/"), "Resend verification")
        for path in ("/posts/new/", f"/messages/start/{tutor.pk}/", "/student/requests/new/"):
            self.assertRedirects(self.client.post(path, {"body":"Sample"}), "/", fetch_redirect_response=False)
        self.assertFalse(FeedPost.objects.exists())
        self.assertFalse(Conversation.objects.exists())
        self.assertEqual(self.client.post("/api/enquiries/").json()["code"], "email_unverified")
        pending.email_verified = True
        pending.save()
        self.client.post("/posts/new/", {"body":"Sample"})
        self.assertEqual(FeedPost.objects.count(), 1)

    @override_settings(SERVER_ALERT_EMAIL="alert@example.invalid", EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_alert(self):
        from django.core.cache import cache
        cache.delete("ts-server-error-alert")
        self.addCleanup(cache.delete, "ts-server-error-alert")
        self.assertTrue(alert())
        self.assertFalse(alert())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("HTTP 500", mail.outbox[0].body)
