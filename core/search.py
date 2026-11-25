from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import render

from accounts.models import User
from core.auth import AuthedRequest, verified_required
from posts.models import SEARCH_CONFIG
from posts.queries import feed_posts
from universities.models import Course, University

MAX_QUERY = 100


@verified_required
def search(request: AuthedRequest) -> HttpResponse:
    q = " ".join(request.GET.get("q", "").split())[:MAX_QUERY]
    context: dict[str, object] = {"q": q}
    if q:
        query = SearchQuery(q, config=SEARCH_CONFIG, search_type="websearch")
        # Posts: only what you could see anyway (your university), best match first.
        context["posts"] = (
            feed_posts(request.user)
            .filter(search_vector=query)
            .annotate(rank=SearchRank(F("search_vector"), query))
            .order_by("-rank", "-created_at")[:30]
        )
        # People and courses: by name, ignoring accents (e, ë and c, ç).
        context["people"] = (
            User.objects.filter(is_active=True, display_name__unaccent__icontains=q)
            .select_related("university", "professor_profile__faculty")
            .order_by("display_name")[:10]
        )
        context["courses"] = (
            Course.objects.filter(university__in=University.objects.visible_to(request.user))
            .filter(Q(name__unaccent__icontains=q) | Q(code__iexact=q))
            .select_related("university")
            .order_by("name")[:10]
        )
    return render(request, "core/search.html", context)
