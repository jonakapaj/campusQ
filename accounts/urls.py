from django.urls import path

from accounts import onboarding, professor_views, views

urlpatterns = [
    path("u/<int:pk>/", views.profile, name="profile"),
    path("settings/profile/", views.profile_edit, name="profile_edit"),
    path("welcome/<int:step>/", onboarding.onboarding, name="onboarding"),
    path("welcome/skip/", onboarding.onboarding_skip, name="onboarding_skip"),
    path("settings/delete/", views.delete_account, name="delete_account"),
    path("settings/professor/", professor_views.professor_request, name="professor_request"),
    path("review/professors/", professor_views.review_list, name="review_professors"),
    path("review/professors/<int:pk>/", professor_views.review_decide, name="review_decide"),
]
