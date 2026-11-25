from django.contrib.staticfiles import finders
from django.db import connection
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.http.response import HttpResponseBase
from django.shortcuts import redirect, render
from django.templatetags.static import static

from core.auth import AuthedRequest, verified_required
from core.pagination import keyset_page, more_url
from events.views import upcoming as upcoming_events
from posts.queries import feed_posts
from social.models import CourseFollow, UserFollow

PAGE_SIZE = 20


def home(request: HttpRequest) -> HttpResponseBase:
    if request.user.is_authenticated:
        return feed(request)
    return render(request, "core/home.html")


@verified_required
def feed(request: AuthedRequest) -> HttpResponse:
    user = request.user
    followed_users = UserFollow.objects.filter(follower=user).values("followed")
    followed_courses = CourseFollow.objects.filter(user=user).values("course")
    follows_anything = (
        UserFollow.objects.filter(follower=user).exists()
        or CourseFollow.objects.filter(user=user).exists()
    )
    tab = request.GET.get("tab") or ("following" if follows_anything else "university")
    if tab not in {"following", "university"}:
        tab = "university"

    posts = feed_posts(user)
    if tab == "following":
        # Still inside visible_to(): following someone never reveals posts you couldn't see.
        # Anonymous questions never come in via "people you follow": that alone
        # would tell you who asked.
        posts = posts.filter(
            Q(author__in=followed_users, is_anonymous=False)
            | Q(course__in=followed_courses)
            | Q(author=user)
        )
    page = keyset_page(posts, request.GET.get("cursor"), PAGE_SIZE)
    next_url = more_url(page, tab=tab)
    if request.headers.get("HX-Request") == "true":
        return render(request, "core/_post_items.html", {"items": page.items, "more_url": next_url})
    return render(
        request,
        "core/feed.html",
        {
            "items": page.items,
            "more_url": next_url,
            "tab": tab,
            "follows_anything": follows_anything,
            "events": upcoming_events(request)[:3],
        },
    )


def healthz(request: HttpRequest) -> HttpResponse:
    """For the host's health check: the app is up and can reach the database."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")


def service_worker(request: HttpRequest) -> HttpResponse:
    """The service worker must be served from / to control the whole site."""
    path = finders.find("js/sw.js")
    with open(str(path), encoding="utf-8") as f:
        response = HttpResponse(f.read(), content_type="text/javascript")
    response["Cache-Control"] = "no-cache"  # browsers must pick up new versions
    return response


def offline(request: HttpRequest) -> HttpResponse:
    return render(request, "core/offline.html")


def favicon(request: HttpRequest) -> HttpResponse:
    # Resolved per request: at import time the hashed static manifest may not exist
    # yet (CI runs `manage.py check` without collectstatic).
    return redirect(static("icons/icon-192.png"))
