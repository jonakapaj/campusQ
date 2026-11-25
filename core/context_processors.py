from django.conf import settings
from django.http import HttpRequest


def flags(request: HttpRequest) -> dict[str, bool]:
    # The service worker caches static files; in development that would serve stale CSS.
    return {"service_worker_enabled": not settings.DEBUG}


SECTIONS = {
    "home": {"home"},
    "questions": {"question_list", "question_create"},
    "search": {"search"},
    "universities": {"university_list", "university_detail", "course_detail"},
    "events": {"event_list", "event_detail", "event_create"},
    "profile": {"profile_edit", "professor_request", "delete_account"},
}


def nav(request: HttpRequest) -> dict[str, str]:
    """Which main section the page belongs to, for aria-current in the navigation."""
    match = getattr(request, "resolver_match", None)
    name = match.url_name if match else ""
    if name == "profile" and match and str(match.kwargs.get("pk")) == str(request.user.pk):
        return {"nav_section": "profile"}
    for section, names in SECTIONS.items():
        if name in names:
            return {"nav_section": section}
    return {"nav_section": ""}
