from django.contrib import admin
from django.urls import include, path

from core import media
from core import views as core_views

urlpatterns = [
    path("", core_views.home, name="home"),
    path("accounts/", include("allauth.urls")),
    path("", include("accounts.urls")),
    path("", include("universities.urls")),
    path("", include("social.urls")),
    path("", include("posts.urls")),
    path("", include("moderation.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
    path("admin/", admin.site.urls),
    path("media/<path:path>", media.media, name="media"),
]
