from django.urls import path

from events import views

urlpatterns = [
    path("events/", views.event_list, name="event_list"),
    path("events/new/", views.event_create, name="event_create"),
    path("events/<int:pk>/", views.event_detail, name="event_detail"),
    path("events/<int:pk>/attend/", views.event_attend, name="event_attend"),
    path("events/<int:pk>/delete/", views.event_delete, name="event_delete"),
]
