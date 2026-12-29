from django.test import Client
from accounts.models import User
from accounts.tests import BaseAccountsTest
from parents.models import ParentProfile, StudentChild
from messaging.models import Conversation
from marketplace.models import TutorRequest


class CommunityTests(BaseAccountsTest):
    def setUp(self):
        self.parent = self.make_user("family@example.org", "PARENT", full_name="Rita Private",
                                     phone="9988776655", community_visible=True)
        profile = ParentProfile.objects.create(user=self.parent, location=self.location)
        StudentChild.objects.create(parent=profile, name="Private child", school="Private school")
        self.teacher, self.profile = self.make_tutor(full_name="Shyam Teacher")
        self.url = f"/community/{self.parent.pk}/"
        self.chat = self.url + "message/"

    def test_login_private_fields_and_filters(self):
        for url in ("/community/", self.url, self.chat):
            self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.teacher)
        TutorRequest.objects.create(poster=self.parent, title="Request", description="Description")
        for url in ("/community/?city=Howrah&role=PARENT", self.url):
            response = self.client.get(url)
            self.assertContains(response, "Rita")
            for secret in ("Private", self.parent.email, self.parent.phone, "Shibpur-test"):
                self.assertNotContains(response, secret)
        self.assertNotContains(self.client.get("/community/?role=TUTOR"), "Rita")
        self.assertNotContains(self.client.get("/community/?city=Delhi"), "Rita")
        self.assertContains(self.client.get(self.url), "Open tutor requests")

    def test_visibility_and_messaging(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.chat).status_code, 405)
        for _ in range(2):
            self.assertEqual(self.client.post(self.chat).status_code, 302)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Conversation.objects.get().participants.count(), 2)
        other = Client()
        other.force_login(self.parent)
        self.assertEqual(other.post(self.chat).status_code, 404)
        other.post("/community/visibility/", {"visible": "no"})
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.chat).status_code, 404)
        other.post("/community/visibility/", {"visible": "yes"})
        self.assertEqual(self.client.get(self.url).status_code, 200)
        User.objects.filter(pk=self.parent.pk).update(status="SUSPENDED")
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_published_and_draft(self):
        self.client.force_login(self.parent)
        url = f"/community/{self.teacher.pk}/"
        self.assertContains(self.client.get(url), "Full tutor profile")
        self.profile.is_published = False
        self.profile.tagline = "Draft teaching details"
        self.profile.save()
        self.assertEqual(self.client.get(url).status_code, 404)
        User.objects.filter(pk=self.teacher.pk).update(community_visible=True)
        self.assertNotContains(self.client.get(url), "Draft teaching details")
        self.profile.verification_status = "REJECTED"
        self.profile.save()
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_new_signups(self):
        for role, extra in [("parent", {"location": self.location.pk}),
                            ("tutor", {"gender": "OTHER", "teaching_mode": "ONLINE", "city": self.location.pk})]:
            email = role + "@example.net"
            c = Client()
            path = "/register/" + role + "/"
            self.assertContains(c.get(path), "join_community")
            result = c.post(path, dict(email=email, full_name="New Member", password1="SecuRe!5039",
                                      password2="SecuRe!5039", join_community="on", **extra))
            self.assertEqual(result.status_code, 302)
            self.assertTrue(User.objects.get(email=email).community_visible)
            self.assertNotContains(c.get("/community/"), "Hide my card")
            User.objects.filter(email=email).update(email_verified=True)
            self.assertContains(c.get("/community/"), "Hide my card")
