from django.urls import path

from moderation import views

urlpatterns = [
    path("report/<str:kind>/<int:pk>/", views.report, name="report"),
    path("review/reports/", views.queue, name="moderation_queue"),
    path("review/reports/<int:pk>/", views.act, name="moderation_act"),
]
