"""Public pages, error handlers, and static content views."""
from django.shortcuts import get_object_or_404, render

from core.models import Subject, SubjectCategory
from core.feed import home_feed
from locations.models import Location
from locations.search import scope
from django.core.paginator import Paginator
from tutors.models import TeachingMode, TutorProfile, VerificationStatus


def home(request):
    places, filters = scope(request.GET)
    context = {
        "shared_post": request.session.pop("shared_post", None) if request.user.is_authenticated else None,
        **filters, **home_feed(request.GET, request.user, places),
        "spotlight": ("mathematics", "physics", "chemistry", "biology", "english", "computer-science"),
        "popular_subjects": Subject.objects.filter(is_active=True, is_deleted=False),
        "popular_locations": Location.objects.filter(is_active=True, is_deleted=False).order_by("pk")[:12],
        "subject_categories": SubjectCategory.objects.all()[:8],
        "teaching_modes": TeachingMode.choices,
        "meta_title": "TutorSetu — Find the Right Tutor. Learn the Right Way.",
        "meta_description": "Discover trusted local and online tutors across Kolkata and Howrah. Search by subject, class, board, budget and location.",
    }
    return render(request, "core/home.html", context)


def about(request):
    return render(request, "core/about.html", {
        "meta_title": "About TutorSetu",
        "meta_description": "TutorSetu connects students, parents and trusted tutors across Kolkata, Howrah and West Bengal.",
    })


def how_it_works(request):
    return render(request, "core/how_it_works.html", {
        "meta_title": "How TutorSetu Works",
        "meta_description": "Search tutors, compare profiles, send enquiries and start learning — how TutorSetu works for students, parents and tutors.",
    })


def become_a_tutor(request):
    return render(request, "core/become_a_tutor.html", {
        "meta_title": "Become a Tutor | TutorSetu",
        "meta_description": "Join TutorSetu as a tutor. Create a professional profile, get verified and connect with students in Kolkata and Howrah.",
    })


def subjects(request):
    categories = SubjectCategory.objects.filter(is_deleted=False).prefetch_related("subjects")
    return render(request, "core/subjects.html", {
        "categories": categories,
        "meta_title": "Subjects | TutorSetu",
        "meta_description": "Browse tutors by subject — Mathematics, Physics, Chemistry, Bengali, Computer Science and more.",
    })


def subject_detail(request, slug):
    subject = get_object_or_404(
        Subject.objects,
        slug=slug, is_active=True, is_deleted=False,
    )
    tutors = subject.tutors.public().select_related("user","city").prefetch_related("subjects","classes","verifications").distinct()[:24]
    return render(request, "core/subject_detail.html", {
        "subject": subject, "tutors": tutors,
        "meta_title": f"{subject.name} Tutors in Kolkata & Howrah | TutorSetu",
        "meta_description": f"Find verified {subject.name} tutors near you on TutorSetu.",
    })


def locations(request):
    all_locations, filters = scope(request.GET)
    if all_locations is None:
        all_locations = Location.objects.filter(is_active=True, is_deleted=False)
    return render(request, "core/locations.html", {
        **filters, "locations": Paginator(all_locations, 60).get_page(request.GET.get("page")),
        "meta_title": "Tutoring Locations | TutorSetu",
        "meta_description": "Find tutors across Shibpur, Howrah Maidan, Salt Lake, New Town and more.",
    })


def location_detail(request, slug):
    location = get_object_or_404(Location, slug=slug, is_active=True, is_deleted=False)
    tutors = (
        TutorProfile.objects.public().filter(city=location)
        | TutorProfile.objects.public().filter(teaching_areas__location=location)
    ).distinct().select_related("user", "city").prefetch_related("subjects","classes","verifications")[:24]
    return render(request, "core/location_detail.html", {
        "location": location, "tutors": tutors,
        "meta_title": f"Tutors in {location.area}, {location.city} | TutorSetu",
        "meta_description": f"Find trusted tutors in {location.area}, {location.city} on TutorSetu.",
    })


# ---------------------------------------------------------------------------
# Error handlers — no stack traces, friendly pages
# ---------------------------------------------------------------------------
def error_404(request, exception=None):
    return render(request, "404.html", status=404)


def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_500(request):
    return render(request, "500.html", status=500)
