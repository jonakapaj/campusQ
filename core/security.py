"""Security middleware: request size cap, private caching, Content-Security-Policy."""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.http.response import HttpResponseBase

Handler = Callable[[HttpRequest], HttpResponseBase]


class RequestSizeLimitMiddleware:
    """Refuse oversized bodies before Django spools uploads to disk.

    Django writes uploaded files to temporary storage before any view runs, so our
    5 MB per-image check would come too late to stop someone filling the disk.
    """

    def __init__(self, get_response: Handler) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        try:
            length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        if length > settings.MAX_REQUEST_BYTES:
            return HttpResponse("Request too large", status=413, content_type="text/plain")
        return self.get_response(request)


class PrivateCacheMiddleware:
    """Pages for signed-in users are never stored: not by proxies, not in the
    browser's back/forward cache. On a shared lab computer, pressing Back after
    signing out must not show someone's feed or an anonymous question.
    """

    def __init__(self, get_response: Handler) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        response = self.get_response(request)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and "Cache-Control" not in response:
            response["Cache-Control"] = "no-store"
        return response


class ContentSecurityPolicyMiddleware:
    """A strict CSP: our own scripts, styles and images only; no inline code."""

    def __init__(self, get_response: Handler) -> None:
        self.get_response = get_response
        header = (
            "Content-Security-Policy-Report-Only"
            if settings.CSP_REPORT_ONLY
            else "Content-Security-Policy"
        )
        self.header = header
        self.policy = "; ".join(f"{k} {v}" for k, v in settings.CSP_DIRECTIVES.items())

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        response = self.get_response(request)
        response.headers.setdefault(self.header, self.policy)
        return response
