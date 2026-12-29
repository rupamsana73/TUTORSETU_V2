"""Member-only directory. A basic card never publishes a draft tutor profile."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit

from accounts.models import User
from marketplace.models import TutorRequest
from messaging.services import get_or_create_conversation
from tutors.models import TutorProfile
from .social import hidden
from .ratelimits import RATE_LIMITS


def members():
    parents = Q(role="PARENT", parent_profile__is_deleted=False, community_visible=True)
    tutors = Q(role="TUTOR", pk__in=TutorProfile.objects.eligible().values("user_id")) & (
        Q(community_visible=True) | Q(community_visible=None, tutor_profile__is_published=True)
    )
    return User.objects.filter(parents | tutors, email_verified=True, is_active=True, status="ACTIVE",
                               is_staff=False, is_superuser=False).select_related(
        "parent_profile__location", "tutor_profile__city"
    )


def card(member):
    tutor = member.tutor_profile if member.is_tutor else None
    location = tutor.city if tutor else member.parent_profile.location
    first = (member.full_name.split() or [""])[0]
    if not first or "@" in first or any(c.isdigit() for c in first):
        first = member.get_role_display()
    return dict(pk=member.pk, name=first, role=member.get_role_display(),
                city=location.city if location else "", joined=member.date_joined,
                tutor=tutor if tutor and tutor.is_published else None)


@login_required
def directory(request):
    role = request.GET.get("role", "")
    city = request.GET.get("city", "").strip()[:100]
    people = members().exclude(pk__in=hidden(request.user))
    if role in ("TUTOR", "PARENT"):
        people = people.filter(role=role)
    if city:
        people = people.filter(Q(role="TUTOR", tutor_profile__city__city__icontains=city)
                               | Q(role="PARENT", parent_profile__location__city__icontains=city))
    page = Paginator(people.order_by("-date_joined", "-pk"), 12).get_page(request.GET.get("page"))
    return render(request, "core/community.html", {
        "cards": [card(person) for person in page], "page": page, "role": role, "city": city,
        "listed": members().filter(pk=request.user.pk).exists(),
    })


@login_required
def profile(request, pk):
    member = get_object_or_404(members().exclude(pk__in=hidden(request.user)), pk=pk)
    requests = []
    if member.is_parent:
        requests = TutorRequest.objects.filter(
            poster=member, status__in=["OPEN", "RESPONDED"], is_deleted=False
        ).select_related("subject")[:6]
    return render(request, "core/community_profile.html",
                  {"person": card(member), "open_requests": requests})


@login_required
@require_POST
def visibility(request):
    if request.user.role not in ("PARENT", "TUTOR") or request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    request.user.community_visible = request.POST.get("visible") == "yes"
    request.user.save(update_fields=["community_visible"])
    messages.success(request, "Community preference saved.")
    return redirect("core:community")


@login_required
@require_POST
@ratelimit(key="user", rate=RATE_LIMITS["message"], method="POST", block=True)
def connect(request, pk):
    other = get_object_or_404(members().exclude(pk=request.user.pk).exclude(pk__in=hidden(request.user)), pk=pk)
    conversation = get_or_create_conversation([request.user, other])
    return redirect("messaging:conversation", conversation_id=conversation.pk)
