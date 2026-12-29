"""Custom middleware: hardened security headers."""
from django.conf import settings


class SecurityHeadersMiddleware:
    """Adds privacy/security headers on every response.

    HSTS and cookie security are handled by Django's SecurityMiddleware in
    production; this middleware adds the always-on extras.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code >= 500 and not settings.DEBUG:
            from .alerts import alert
            alert()
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        popup = getattr(request, "google_popup", False)
        if popup or request.path.startswith("/auth/google/"):
            response["Cache-Control"] = "private, no-store"
        if popup:
            response["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
        if not settings.DEBUG:
            gis = " https://accounts.google.com/gsi/" if popup else ""
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; "
                "img-src 'self' data: https:; "
                f"style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net{gis + 'style' if popup else ''}; "
                f"script-src 'self' https://cdn.jsdelivr.net{gis + 'client' if popup else ''}; "
                "font-src 'self' https://cdn.jsdelivr.net; "
                f"connect-src 'self'{gis}; frame-src 'self'{gis}; frame-ancestors 'none'",
            )
        if (getattr(request, "user", None) and request.user.is_authenticated) or request.path.startswith(
            ("/admin/", "/reset-password/", "/admin-invite/", "/verify-email/", "/messages/")
        ):
            response["Cache-Control"] = "private, no-store"
            # Keep the Origin header on same-site form posts, but send no cross-site referrer.
            response["Referrer-Policy"] = "same-origin"
        return response
