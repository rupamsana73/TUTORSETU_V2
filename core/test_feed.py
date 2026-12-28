from django.urls import reverse

from accounts.tests import BaseAccountsTest
from marketplace.models import TutorRequest


class HomeFeedTests(BaseAccountsTest):
    def test_empty_feed_has_no_sample_cards(self):
        for kind in ("all", "tutor", "request"):
            response = self.client.get("/", {"feed": kind})
            self.assertEqual(len(response.context["posts"]), 0)
            self.assertNotContains(response, "feed-demo")
            self.assertNotContains(response, "View sample")

    def test_public_tutor_and_open_request_are_the_only_listings(self):
        teacher, tutor = self.make_tutor(full_name="Published Tutor")
        student = self.make_user("private@example.org", "STUDENT", full_name="Private Student")
        item = TutorRequest.objects.create(poster=student, title="Private title", description="Private text")
        response = self.client.get("/")
        posts = response.context["posts"]
        self.assertEqual(posts[0]["url"], reverse("tutors:detail", args=[tutor.slug]))
        self.assertEqual(posts[1]["url"], reverse("marketplace:request_detail", args=[item.pk]))
        self.assertNotContains(response, "Private")
        self.assertNotContains(response, student.email)
        self.assertEqual(len(posts), 2)
        self.assertNotContains(response, "More posts")
        tutor.is_published = False
        tutor.save()
        item.status = "CLOSED"
        item.save()
        self.assertEqual(len(self.client.get("/").context["posts"]), 0)

    def test_my_posts_only_shows_the_signed_in_members_live_posts(self):
        teacher, tutor = self.make_tutor()
        self.assertNotContains(self.client.get("/?feed=mine"), "My posts")
        for role in ("STUDENT", "PARENT"):
            member = self.make_user(role.lower()+"@example.org", role)
            self.client.force_login(member)
            self.assertContains(self.client.get("/?feed=mine"), "No open requests yet")
            item = TutorRequest.objects.create(poster=member, title="Private", description="Private")
            response = self.client.get("/?feed=mine")
            self.assertEqual([p["url"] for p in response.context["posts"]],
                             [reverse("marketplace:request_detail", args=[item.pk])])
        self.client.force_login(teacher)
        posts = self.client.get("/?feed=mine").context["posts"]
        self.assertEqual([p["url"] for p in posts], [reverse("tutors:detail", args=[tutor.slug])])
        tutor.is_published = False
        tutor.save()
        self.assertContains(self.client.get("/?feed=mine"), "No live tutor post yet")
