"""Member discussions. Directory cards and tutor requests keep their own publishing rules."""
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit

from accounts.models import PUBLIC_REGISTRATION_ROLES, User
from locations.search import DISTRICTS
from .models import FeedComment, FeedPost, MemberBlock, TeacherFollow


def member(user):
    return bool(user and user.is_authenticated and user.is_active and not user.is_account_blocked
                and user.role in PUBLIC_REGISTRATION_ROLES and not user.is_platform_admin and not user.is_staff)


def hidden(user):
    return MemberBlock.objects.filter(owner=user).values_list("target_id", flat=True).union(
        MemberBlock.objects.filter(target=user).values_list("owner_id", flat=True))


def guard_contact(user, other_id):
    if MemberBlock.objects.filter(Q(owner=user, target_id=other_id) | Q(target=user, owner_id=other_id)).exists():
        raise PermissionDenied


def guard_chat(user, others):
    if others.filter(pk__in=hidden(user)).exists():
        raise PermissionDenied


def visible(user, model=FeedPost):
    if not member(user):
        return model.objects.none()
    qs = model.objects.filter(is_deleted=False, author__status="ACTIVE", author__is_active=True,
                              author__role__in=PUBLIC_REGISTRATION_ROLES, author__is_staff=False,
                              author__is_superuser=False).exclude(author__in=hidden(user))
    if model == FeedComment:
        qs = qs.filter(post__in=visible(user))
    return qs.select_related("author").order_by("-pk")


def cards(user):
    comments = visible(user, FeedComment).filter(post=OuterRef("pk")).order_by().values("post")
    likes = FeedPost.likes.through.objects.filter(feedpost_id=OuterRef("pk"))
    return visible(user).annotate(
        liked=Exists(likes.filter(user=user)),
        saved=Exists(FeedPost.saves.through.objects.filter(feedpost_id=OuterRef("pk"), user=user)),
        following=Exists(TeacherFollow.objects.filter(follower=user, teacher_id=OuterRef("author_id"))),
        like_count=Subquery(likes.values("feedpost_id").annotate(n=Count("*")).values("n")),
        comment_count=Subquery(comments.annotate(n=Count("*")).values("n")),
    )


def label(author):
    if author.is_student:
        return "Student"
    first = (author.full_name.split() or [""])[0]
    return first if first and not re.search(r"[@\d]", first) else author.get_role_display()


def present(post):
    post.display = label(post.author)
    post.path = reverse("core:thread", args=[post.pk])
    post.share = (settings.PUBLIC_ORIGIN or "https://tutorsetu-v2.vercel.app") + post.path
    return post


class Timeline:
    """Interleave discussions with directory cards, fetching only the requested slice."""
    def __init__(self, discussions, listings):
        self.discussions = discussions
        self.listings = listings
        self.total = discussions.count()

    def __len__(self):
        return self.total + len(self.listings)

    def split(self, n):
        social = min(self.total, max((n + 1) // 2, n - len(self.listings)))
        return social, n - social

    def __getitem__(self, page):
        start, left = self.split(page.start)
        end, right = self.split(page.stop)
        rows = iter(self.discussions[start:end])
        listings = iter(self.listings[left:right])
        return [dict(kind="social", entry=present(next(rows)))
                if self.split(i+1)[0] > self.split(i)[0] else next(listings)
                for i in range(page.start, page.stop)]


def timeline(user, tab, listings, places, params):
    if not member(user):
        return listings
    posts = cards(user)
    if tab == "saved":
        posts = posts.filter(saved=True)
    elif tab == "following":
        posts = posts.filter(following=True)
    elif tab == "mine":
        posts = posts.filter(author=user)
    elif tab == "tutor":
        posts = posts.filter(author__role="TUTOR")
    elif tab == "request":
        return listings
    if places is not None:
        # Discussions only carry an optional district, never an inferred home address.
        if params.get("area"):
            return listings
        posts = posts.filter(district=params.get("district"))
    return Timeline(posts, listings)


def back(request):
    url = request.POST.get("back", "")
    if url.startswith("/") and url_has_allowed_host_and_scheme(url, allowed_hosts=set(), require_https=True):
        return redirect(url)
    return redirect("core:home")


def clean_text(request, limit):
    text = request.POST.get("body", "").strip()
    if not text or len(text) > limit or "\x00" in text:
        messages.error(request, f"Enter between 1 and {limit} characters.")
    elif re.search(r"@|(?:\d[\s().+-]*){10}", text):
        messages.error(request, "Remove phone numbers and email addresses before posting.")
    else:
        return text


@login_required
def thread(request, pk):
    entry = present(get_object_or_404(cards(request.user), pk=pk))
    replies = visible(request.user, FeedComment).filter(post=entry)
    page = Paginator(replies, 15).get_page(request.GET.get("page"))
    for reply in page:
        reply.display = label(reply.author)
    return render(request, "core/thread.html", {"entry": entry, "replies": page, "districts": DISTRICTS})


@login_required
@require_POST
@ratelimit(key="user", rate="12/h", method="POST", block=True)
def publish(request):
    if not member(request.user):
        raise PermissionDenied
    text = clean_text(request, 1500)
    if not text:
        return redirect("core:home")
    district = request.POST.get("district")
    FeedPost.objects.create(author=request.user, body=text, district=district if district in DISTRICTS else "")
    messages.success(request, "Posted to the learning feed.")
    return redirect("core:home")


@login_required
@require_POST
@ratelimit(key="user", rate="90/m", method="POST", block=True)
def react(request, pk, action):
    user = request.user
    post = get_object_or_404(visible(user), pk=pk)
    if action in ("like", "unlike", "save", "unsave"):
        relation = post.likes if action.endswith("like") else post.saves
        if action.startswith("un"):
            relation.remove(user)
        else:
            relation.add(user)
        if request.headers.get("X-Feed-Action") == "1":
            return JsonResponse({"likes": post.likes.count() if action.endswith("like") else None})
        return back(request)
    if post.author_id != user.pk:
        raise PermissionDenied
    if action == "delete":
        post.delete()
        messages.success(request, "Post removed.")
        return redirect("core:home")
    if action != "edit":
        raise Http404
    text = clean_text(request, 1500)
    if text:
        post.body = text
        district = request.POST.get("district")
        post.district = district if district in DISTRICTS else ""
        post.save(update_fields=["body", "district", "updated_at"])
    return redirect("core:thread", pk=pk)


@login_required
@require_POST
@ratelimit(key="user", rate="30/h", method="POST", block=True)
def comment(request, pk):
    post = get_object_or_404(visible(request.user), pk=pk)
    text = clean_text(request, 500)
    if text:
        FeedComment.objects.create(post=post, author=request.user, body=text)
    return redirect("core:thread", pk=pk)


@login_required
@require_POST
def remove_comment(request, pk):
    reply = get_object_or_404(visible(request.user, FeedComment), pk=pk)
    if request.user.pk not in (reply.author_id, reply.post.author_id):
        raise PermissionDenied
    reply.delete()
    return redirect("core:thread", pk=reply.post_id)


@login_required
@require_POST
@ratelimit(key="user", rate="60/h", method="POST", block=True)
def relationship(request, pk, action):
    user = request.user
    if not member(user) or pk == user.pk:
        raise PermissionDenied
    if action == "unblock":
        user.member_blocks.filter(target_id=pk).delete()
        return redirect("core:blocks")
    if action == "unfollow":
        user.teacher_follows.filter(teacher_id=pk).delete()
        return back(request)
    other = get_object_or_404(User, pk=pk, is_active=True, status="ACTIVE", role__in=PUBLIC_REGISTRATION_ROLES,
                              is_staff=False, is_superuser=False)
    if action == "block":
        with transaction.atomic():
            MemberBlock.objects.get_or_create(owner=user, target=other)
            TeacherFollow.objects.filter(Q(follower=user, teacher=other) | Q(follower=other, teacher=user)).delete()
        messages.success(request, "Member blocked. Manage blocks from the feed.")
        return redirect("core:home")
    if action != "follow" or not other.is_tutor or User.objects.filter(pk=pk, pk__in=hidden(user)).exists():
        raise Http404
    TeacherFollow.objects.get_or_create(follower=user, teacher=other)
    return back(request)


@login_required
def blocks(request):
    if not member(request.user):
        raise PermissionDenied
    page = Paginator(request.user.member_blocks.select_related("target").order_by("-pk"), 20).get_page(request.GET.get("page"))
    for block in page:
        block.display = label(block.target)
    return render(request, "core/blocks.html", {"blocks": page})
