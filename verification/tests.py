from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from pypdf import PdfWriter

from core.test_security import SecurityFixtureMixin
from .models import TutorVerification


def uploads():
    image, pdf = BytesIO(), BytesIO()
    Image.new("RGB", (8, 8), "red").save(image, "PNG")
    writer = PdfWriter()
    writer.add_blank_page(72, 72)
    writer.write(pdf)
    return {
        "id_document": SimpleUploadedFile("id.png", image.getvalue(), "image/png"),
        "qualification_certificate": SimpleUploadedFile("degree.pdf", pdf.getvalue(), "application/pdf"),
    }


@override_settings(RATELIMIT_ENABLE=False)
class AutomaticChecks(SecurityFixtureMixin, TestCase):
    def setUp(self):
        self.login_as(self.tutor_user)
        self.url = reverse("verification:submit")

    def test_profile_check_and_recheck(self):
        self.tutor_user.full_name = "Demo Tutor"
        self.tutor_user.save()
        self.tutor.about = "I teach algebra."
        self.tutor.highest_qualification = "MSc"
        self.tutor.institution = "Test College"
        self.tutor.hourly_fee = 350
        self.tutor.save()
        self.tutor.classes.add(self.class_level)
        self.assertFalse(self.tutor.auto_checked)
        self.assertContains(self.client.post(self.url, uploads(), follow=True),
                            "Profile checks passed automatically")
        self.assertTrue(self.tutor.auto_checked)
        self.assertFalse(self.tutor.is_verified)
        self.assertFalse(self.tutor.badges.exists())
        self.tutor.classes.clear()
        self.assertFalse(self.tutor.auto_checked)

    def test_bad_files_never_reach_queue(self):
        data = uploads()
        data["id_document"] = SimpleUploadedFile("id.pdf", b"%PDF-fake", "application/pdf")
        self.assertContains(self.client.post(self.url, data), "Choose a readable")
        data = uploads()
        data["qualification_certificate"] = uploads()["id_document"]
        self.assertContains(self.client.post(self.url, data), "already selected")
        self.assertFalse(TutorVerification.objects.exists())

    def test_duplicate_and_stale_reviews(self):
        self.client.post(self.url, uploads())
        self.client.post(self.url, uploads())
        old = self.tutor.verifications.get()
        self.login_as(self.admin)
        decision = reverse("manage:verification_decide", args=[old.pk])
        self.client.post(decision, {"action": "changes", "reason": "Unclear scan"})
        self.login_as(self.tutor_user)
        self.client.post(self.url, uploads())
        self.assertEqual(self.tutor.verifications.count(), 2)
        self.login_as(self.admin)
        self.client.post(decision, {"action": "approve"})
        self.tutor.refresh_from_db()
        self.assertFalse(self.tutor.is_verified)
        url = reverse("manage:verification_decide", args=[self.tutor.verifications.first().pk])
        self.client.post(url, {"action": "approve"})
        self.tutor.refresh_from_db()
        self.assertFalse(self.tutor.is_verified)
        self.client.post(url, {"action": "approve", "identity_checked": "yes", "certificate_checked": "yes"})
        self.tutor.refresh_from_db()
        self.assertTrue(self.tutor.is_verified)

    def test_admin_document_and_profile_checks(self):
        self.client.post(self.url, uploads())
        review = self.tutor.verifications.get()
        doc = review.documents.first()
        path = reverse("manage:verification_document", args=[doc.pk])
        self.assertEqual(self.client.get(path).status_code, 403)
        self.login_as(self.admin)
        self.assertContains(self.client.get(reverse("manage:verification_detail", args=[review.pk])),
                            "identity_checked")
        response = self.client.get(path)
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))
        self.assertIn("no-store", response["Cache-Control"])
        self.assertTrue(b"".join(response.streaming_content))
        doc.delete()
        self.assertEqual(self.client.get(path).status_code, 404)
        self.client.post(reverse("manage:verification_decide", args=[review.pk]), {
            "action": "approve", "identity_checked": "yes", "certificate_checked": "yes"})
        self.tutor.refresh_from_db()
        self.assertFalse(self.tutor.is_verified)
