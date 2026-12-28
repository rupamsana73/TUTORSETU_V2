from django.urls import reverse
from accounts.tests import BaseAccountsTest
from marketplace.models import TutorRequest
from .models import Location, TutorTeachingArea
from .search import DISTRICTS, scope


class PostalTests(BaseAccountsTest):
    def test_catalog(self):
        rows = self.client.get("/locations/catalog/").json()["areas"]
        self.assertGreater(len(rows), 2500)
        self.assertTrue(set(DISTRICTS).issubset({city for _, city, _ in rows}))
        self.assertIn(["Domjur", "Howrah", "711405"], rows)
        self.assertIn(["Park Street", "Kolkata", "700016"], rows)
        self.assertEqual(Location.objects.get(slug="new-town-kolkata").city, "North 24 Parganas")
        self.assertContains(self.client.get("/locations/?area=711405"), "Domjur")

    def test_radius_and_unmapped(self):
        found, _ = scope({"area": "Shibpur · 711102", "radius": "5"})
        self.assertTrue(found.filter(area="Howrah Maidan").exists())
        self.assertFalse(found.filter(area="Barasat").exists())
        found, ctx = scope({"area": "Shibpur-test", "radius": "2"})
        self.assertEqual(list(found), [self.location])
        self.assertIn("only", ctx["area_note"])

    def test_multiple_teaching_areas_and_feed(self):
        teacher, tutor = self.make_tutor()
        place = Location.objects.get(area="Domjur", city="Howrah")
        TutorTeachingArea.objects.create(tutor=tutor, location=place)
        student = self.make_user("student@sample.org", "STUDENT")
        TutorRequest.objects.create(poster=student, location=place, title="Private", description="Private")
        for filters in ({"area": "711405"}, {"area": "domj"}, {"district": "Howrah"}):
            response = self.client.get(reverse("tutors:list"), filters)
            self.assertEqual(list(response.context["tutors"]), [tutor])
            page = self.client.get("/", filters)
            self.assertEqual([p["kind"] for p in page.context["posts"]], ["tutor", "request"])
            self.assertNotContains(page, "Private")
        self.assertEqual(len(self.client.get("/?district=Kolkata").context["posts"]), 0)

    def test_member_updates_own_area(self):
        from parents.models import ParentProfile
        from students.models import StudentProfile
        for role, model, field in (("student", StudentProfile, "preferred_location"),
                                   ("parent", ParentProfile, "location")):
            user = self.make_user(role+"@example.org", role.upper())
            profile = model.objects.create(user=user)
            self.client.force_login(user)
            path = f"/{role}/profile/"
            self.assertRedirects(self.client.post(path, {"location": self.location.pk}), path)
            profile.refresh_from_db()
            self.assertEqual(getattr(profile, field), self.location)
