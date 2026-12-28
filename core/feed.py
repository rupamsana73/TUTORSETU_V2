"""Public home feed. Examples are presentation data, never accounts or leads."""
from itertools import zip_longest
from . import social

from django.core.paginator import Paginator
from django.urls import reverse

from marketplace.models import TutorRequest
from locations.search import in_coverage
from tutors.models import TutorProfile

EXAMPLES = (
    ("tutor", "Ananya Sen", "Howrah", "Mathematics", "Classes 8–10", "₹350/hr",
     "Algebra without the guesswork", "I use small puzzles and graphs to explain equations. We finish each class with a problem you can solve on your own.",
     "Online & at home · English and Bengali · Weekday evenings"),
    ("request", "Student", "Kolkata", "Physics", "Class 11", "Online",
     "Looking for help with mechanics", "I can follow the formulas, but I get stuck drawing force diagrams. Looking for two evening lessons a week.",
     "CBSE · Prefer Tuesdays and Thursdays · Budget ₹400 per lesson"),
    ("tutor", "Arjun Das", "Kolkata", "English", "Classes 6–9", "₹300/hr",
     "Build confidence in spoken English", "We read short stories, act out conversations and work on pronunciation in a relaxed one-to-one class.",
     "Online · Weekend mornings · Reading and creative writing"),
    ("request", "Student", "Howrah", "Computer science", "Class 12", "At home",
     "Need a Python tutor for board exams", "I want to practise functions, file handling and SQL with a tutor who can explain my mistakes.",
     "Two lessons a week · Bengali or English · After school"),
    ("tutor", "Nandini Roy", "Howrah", "Biology", "Classes 11–12", "₹450/hr",
     "From cell diagrams to exam answers", "Bring a chapter you find confusing. We will map its key ideas, draw the diagrams and practise short answers.",
     "Online · ISC and CBSE · Saturday afternoons"),
    ("request", "Student", "Kolkata", "Mathematics", "Class 9", "Online",
     "Can someone help me with geometry?", "I need help working out which theorem to use in a proof. Weekend mornings work best.",
     "ICSE · One-to-one · One session a week"),
)


def home_feed(params, viewer=None, places=None):
    tab = params.get("feed", "all")
    member = social.member(viewer)
    mine = tab == "mine" and member
    if member and tab in ("saved", "discussion"):
        return {"can_view_own_posts": True, "feed_tab": tab,
                "posts": Paginator(social.timeline(viewer, tab, [], places, params), 6).get_page(params.get("page"))}
    if not mine and not (member and tab == "following") and tab not in ("all", "tutor", "request"):
        tab = "all"
    tutors, requests = [], []
    if tab != "request" and (not mine or viewer.is_tutor):
        profiles = TutorProfile.objects.public()
        if member:
            profiles = profiles.exclude(user__in=social.hidden(viewer))
        if tab == "following":
            profiles = profiles.filter(user__followers__follower=viewer)
        if places is not None:
            profiles = in_coverage(profiles, places)
        if mine:
            profiles = profiles.filter(user=viewer)
        for tutor in profiles.select_related("user", "city").prefetch_related(
                "subjects", "classes").order_by("-updated_at", "-pk")[:12]:
            subjects = ", ".join(s.name for s in tutor.subjects.all()[:3])
            tutors.append(dict(kind="tutor", name=tutor.user.full_name, city=tutor.city.city if tutor.city else "",
                               subject=subjects, level=", ".join(c.name for c in tutor.classes.all()[:3]),
                               label=tutor.fee_display(), title=tutor.tagline or subjects or "Tutoring available",
                               body=tutor.about[:240] or tutor.get_teaching_mode_display(),
                               url=reverse("tutors:detail", args=[tutor.slug]), updated=tutor.updated_at))
    if tab not in ("tutor", "following") and (not mine or not viewer.is_tutor):
        # Keep names, child records, exact locations and free-text requirements off the homepage.
        open_requests = TutorRequest.objects.filter(
                status__in=["OPEN", "RESPONDED"], is_deleted=False, poster__is_active=True,
                poster__status="ACTIVE", poster__role__in=["STUDENT", "PARENT"]
        )
        if member:
            open_requests = open_requests.exclude(poster__in=social.hidden(viewer))
        if places is not None:
            open_requests = open_requests.filter(location__in=places)
        if mine:
            open_requests = open_requests.filter(poster=viewer)
        rows = open_requests.select_related("subject", "class_level", "location", "poster").order_by("-created_at", "-pk")
        for item in (rows if mine else rows[:12]):
            subject = item.subject.name if item.subject else ""
            level = item.class_level.name if item.class_level else ""
            requests.append(dict(kind="request", name=item.poster.get_role_display(),
                                 city=item.location.city if item.location else "", subject=subject, level=level,
                                 label=item.get_mode_display(), title=f"Looking for a {subject} tutor" if subject else "Tutor wanted",
                                 body="Open for tutor applications. See the request for lesson preferences.",
                                 url=reverse("marketplace:request_detail", args=[item.pk]), updated=item.created_at))
    for kind, name, city, subject, level, label, title, body, detail in EXAMPLES:
        if places is None and tab in ("all", kind):
            (tutors if kind == "tutor" else requests).append(dict(
                kind=kind, name=name, city=city, subject=subject, level=level, label=label,
                title=title, body=body, detail=detail, demo=True))
    posts = [post for pair in zip_longest(tutors, requests) for post in pair if post]
    posts = social.timeline(viewer, tab, posts, places, params)
    return {"can_view_own_posts": bool(member), "feed_tab": tab, "posts": Paginator(posts, 6).get_page(params.get("page"))}
