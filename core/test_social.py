from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from accounts.tests import BaseAccountsTest
from messaging.services import get_or_create_conversation
from reports.models import Report
from .models import FeedPost, FeedComment, MemberBlock, TeacherFollow


class SocialTests(BaseAccountsTest):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.teacher = User.objects.create_user("t@example.org", email_verified=True, role="TUTOR", full_name="Tutor Example")
        cls.student = User.objects.create_user("s@example.org", email_verified=True, role="STUDENT", full_name="Student Secret")
        cls.parent = User.objects.create_user("p@example.org", email_verified=True, role="PARENT", full_name="Parent Example")

    def setUp(self):
        self.post = FeedPost.objects.create(author=self.teacher, body="Algebra session")
        self.path = f"/posts/{self.post.pk}/"
        self.client.force_login(self.student)

    def test_login_csrf_and_privacy(self):
        guest = Client()
        self.assertNotContains(guest.get("/"), self.post.body)
        self.assertEqual(guest.get(self.path).status_code, 302)
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.student)
        self.assertEqual(protected.post("/posts/new/", {"body":"bad"}).status_code, 403)
        self.assertEqual(self.client.get(self.path+"like/").status_code, 405)
        for body in ("", "a"*1501, "secret@example.org", "9876543210"):
            self.client.post("/posts/new/", {"body": body})
        self.assertEqual(FeedPost.objects.count(), 1)
        self.client.post("/posts/new/", {"body": "<script>alert(1)</script>", "district":"Howrah"})
        self.client.force_login(self.parent)
        page = self.client.get("/?district=Howrah")
        self.assertContains(page, "&lt;script&gt;")
        self.assertNotContains(page, "Student Secret")
        self.assertNotContains(page, self.post.body)

    def test_engagement_and_block(self):
        relation = f"/members/{self.teacher.pk}/"
        for _ in range(2):
            self.client.post(self.path+"like/")
            self.client.post(self.path+"save/")
            self.client.post(relation+"follow/")
        self.assertEqual(self.post.likes.count(), 1)
        self.assertEqual(TeacherFollow.objects.count(), 1)
        for tab in ("all", "following", "saved", "discussion"):
            self.assertContains(self.client.get("/?feed="+tab), self.post.body)
        self.client.post(self.path+"comment/", {"body":"When?"})
        page = self.client.get(self.path)
        for text in ("When?", "WhatsApp", "Facebook", "Liked", "Unfollow"):
            self.assertContains(page,text)
        thread = get_or_create_conversation([self.student,self.teacher])
        self.client.post(relation+"block/")
        self.assertNotContains(self.client.get("/"), self.post.body)
        self.assertEqual(self.client.get(self.path).status_code, 404)
        self.assertFalse(TeacherFollow.objects.exists())
        self.client.force_login(self.teacher)
        self.assertNotContains(self.client.get(self.path), "When?")
        self.assertEqual(self.client.post(f"/messages/{thread.pk}/send/", {"body":"no"}).status_code,403)
        self.client.force_login(self.student)
        self.assertContains(self.client.get("/members/blocked/"), "Unblock")
        self.client.post(relation+"unblock/")
        self.client.post(self.path+"unlike/")
        self.client.post(self.path+"unsave/")
        self.assertFalse(MemberBlock.objects.exists())
        self.assertFalse(self.post.likes.exists())
        self.assertFalse(self.post.saves.exists())

    def test_ownership(self):
        for act in ("edit", "delete"):
            self.assertEqual(self.client.post(self.path+act+"/", {"body":"changed"}).status_code,403)
        self.client.force_login(self.teacher)
        self.client.post(self.path+"edit/", {"body":"Changed"})
        self.assertContains(self.client.get("/?feed=mine"), "Changed")
        self.client.post(self.path+"delete/")
        self.assertEqual(self.client.get(self.path).status_code,404)

    def test_reports_and_moderation(self):
        for kind, target in (("post",self.post),("comment",FeedComment.objects.create(
                author=self.teacher,body="example",post=self.post))):
            url = reverse("reports:report", args=[kind,target.pk])
            self.assertEqual(self.client.get(url).status_code,200)
            self.client.post(url,{"category":"SPAM","description":"Spam"})
        self.assertEqual(Report.objects.count(),2)
        self.client.force_login(User.objects.create_superuser("mod@example.org","pass"))
        self.assertContains(self.client.get(reverse("manage:reports")), "Review content")
        report = Report.objects.get(target_content_type__model="feedpost")
        self.client.post(reverse("manage:report_handle",args=[report.pk]),{"action":"remove_content"})
        self.post.refresh_from_db()
        self.assertTrue(self.post.is_deleted)

    def test_page_query_count(self):
        def measure():
            with CaptureQueriesContext(connection) as log:
                response = self.client.get("/?feed=discussion")
                self.assertEqual(response.status_code,200)
            return len(log)
        initial = measure()
        FeedPost.objects.bulk_create(FeedPost(author=self.teacher,body=str(i)) for i in range(26))
        full = measure()
        print("Discussion page SELECTs (1 vs 6 posts)",initial,full)
        self.assertLessEqual(full, initial)
        for tab, length in (("all",27),("discussion",27)):
            rows=[]
            for page in range(1,(length+5)//6+1):
                rows.extend(self.client.get(f"/?feed={tab}&page={page}").context["posts"])
            self.assertEqual(len(rows),length)
            self.assertEqual(len({r["entry"].pk for r in rows if r["kind"]=="social"}),27)
