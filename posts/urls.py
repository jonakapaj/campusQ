from django.urls import path

from posts import views

urlpatterns = [
    path("posts/new/", views.post_create, name="post_create"),
    path("questions/", views.question_list, name="question_list"),
    path("questions/new/", views.question_create, name="question_create"),
    path("questions/similar/", views.similar_questions, name="similar_questions"),
    path("posts/<int:pk>/", views.post_detail, name="post_detail"),
    path("posts/<int:pk>/edit/", views.post_edit, name="post_edit"),
    path("posts/<int:pk>/delete/", views.post_delete, name="post_delete"),
    path("posts/<int:pk>/react/", views.post_react, name="post_react"),
    path("posts/<int:pk>/comments/", views.comment_create, name="comment_create"),
    path("comments/<int:pk>/delete/", views.comment_delete, name="comment_delete"),
    path("posts/<int:pk>/answers/", views.answer_create, name="answer_create"),
    path("answers/<int:pk>/accept/", views.answer_accept, name="answer_accept"),
    path("answers/<int:pk>/vote/", views.answer_vote, name="answer_vote"),
    path("answers/<int:pk>/endorse/", views.answer_endorse, name="answer_endorse"),
    path("answers/<int:pk>/delete/", views.answer_delete, name="answer_delete"),
]
