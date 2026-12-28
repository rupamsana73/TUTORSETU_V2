from django.urls import reverse

from accounts.models import User
from accounts.tests import BaseAccountsTest
from marketplace.models import TutorRequest


class HomeFeedTests(BaseAccountsTest):
    def test_demo_feed_needs_no_accounts(self):
        response = self.client.get("/")
        self.assertContains(response, 'class="feed-demo"', count=6)
        self.assertEqual(response.context["posts"][0]["kind"], "tutor")
        self.assertContains(response, "View sample profile", count=3)
        self.assertContains(response, "View sample request", count=3)
        self.assertFalse(User.objects.exists())
        self.assertFalse(TutorRequest.objects.exists())
        for kind in ("tutor", "request"):
            response = self.client.get("/", {"feed": kind})
            self.assertEqual([p["kind"] for p in response.context["posts"]], [kind]*3)

    def test_public_tutor_and_open_request_precede_samples(self):
        teacher, tutor = self.make_tutor(full_name="Published Tutor")
        student = self.make_user("private@example.org", "STUDENT", full_name="Private Student")
        item = TutorRequest.objects.create(poster=student, title="Private title", description="Private text")
        response = self.client.get("/")
        posts = response.context["posts"]
        self.assertEqual(posts[0]["url"], reverse("tutors:detail", args=[tutor.slug]))
        self.assertEqual(posts[1]["url"], reverse("marketplace:request_detail", args=[item.pk]))
        self.assertNotContains(response, "Private")
        self.assertNotContains(response, student.email)
        self.assertContains(response, "More posts")
        tutor.is_published = False
        tutor.save()
        item.status = "CLOSED"
        item.save()
        self.assertTrue(all(post.get("demo") for post in self.client.get("/").context["posts"]))
