"""Enforce account status: suspended/banned users are signed out."""
from django.contrib.auth import logout
from django.contrib import messages


class AccountStatusMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.is_account_blocked:
            logout(request)
            messages.error(
                request,
                "Your account access has been restricted. Contact support for help.",
            )
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.method in ("GET", "HEAD", "OPTIONS") or not request.user.is_authenticated or request.user.email_verified:
            return None
        match = request.resolver_match
        if match.namespace == "api":
            if match.url_name in ("login", "logout", "register"):
                return None
            from django.http import JsonResponse
            return JsonResponse({"detail": "Verify your email first.", "code": "email_unverified"}, status=403)
        if (match.namespace in ("marketplace", "messaging", "reviews", "verification")
                or match.view_name in ("tutors:toggle_publish", "core:publish", "core:comment",
                                       "core:react", "core:community_connect", "core:community_visibility")
                or (match.view_name == "core:relationship" and view_kwargs.get("action") == "follow")):
            from django.shortcuts import redirect
            messages.warning(request, "Verify your email before sharing or contacting other members.")
            return redirect("core:home")
