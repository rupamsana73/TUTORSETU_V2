"""Learning feed of published tutor profiles, open requests and member discussions."""
from itertools import zip_longest
from . import social

from django.core.paginator import Paginator
from django.urls import reverse

from marketplace.models import TutorRequest
from locations.search import in_coverage
from tutors.models import TutorProfile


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
    posts = [post for pair in zip_longest(tutors, requests) for post in pair if post]
    posts = social.timeline(viewer, tab, posts, places, params)
    return {"can_view_own_posts": bool(member), "feed_tab": tab, "posts": Paginator(posts, 6).get_page(params.get("page"))}
