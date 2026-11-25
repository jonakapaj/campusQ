from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from core import media, search
from core import views as core_views

urlpatterns = [
    path("", core_views.home, name="home"),
    path("search/", search.search, name="search"),
    path("accounts/", include("allauth.urls")),
    path("", include("accounts.urls")),
    path("", include("universities.urls")),
    path("", include("social.urls")),
    path("", include("posts.urls")),
    path("", include("moderation.urls")),
    path("", include("notifications.urls")),
    path("", include("events.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
    path(settings.ADMIN_URL, admin.site.urls),
    path("healthz", core_views.healthz, name="healthz"),
    path("sw.js", core_views.service_worker, name="service_worker"),
    # Browsers ask for /favicon.ico on their own, even on pages that name an icon.
    path("favicon.ico", core_views.favicon),
    path("offline/", core_views.offline, name="offline"),
    path("media/<path:path>", media.media, name="media"),
]
