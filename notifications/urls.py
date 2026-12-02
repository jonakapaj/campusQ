from django.urls import path

from notifications import views

urlpatterns = [
    path("notifications/", views.notification_list, name="notification_list"),
    path("notifications/read/", views.mark_all_read, name="notifications_read"),
    path("notifications/badge/", views.badge, name="notifications_badge"),
]
