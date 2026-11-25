from datetime import timedelta

import pytest
from django.template import Context, Template
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import ProfessorProfile, User
from events.models import Event
from notifications.models import Notification
from posts.models import Answer, Comment, Post
from social.models import UserFollow
from tests.factories import (
    CourseFactory,
    FacultyFactory,
    PostFactory,
    UniversityFactory,
    UserFactory,
    professor,
    teach,
    unverified_professor,
)
from universities.models import University

BADGE = 'class="badge-professor"'


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def prof(uni: University) -> User:
    p = professor(university=uni, display_name="Arben Leka")
    ProfessorProfile.objects.filter(user=p).update(
        academic_title="PROF_DR", faculty=FacultyFactory.create(university=uni, name="FSHN")
    )
    return User.objects.get(pk=p.pk)


@pytest.fixture
def viewer(uni: University) -> User:
    return UserFactory.create(university=uni)


def test_badge_tag_renders_nothing_for_none() -> None:
    html = Template("{% load badges %}[{% user_badge person %}]").render(Context({"person": None}))
    assert html == "[]"


@pytest.mark.django_db
def test_badge_appears_everywhere_a_verified_professor_is_shown(
    client: Client, prof: User, viewer: User, uni: University
) -> None:
    course = CourseFactory.create(university=uni)
    teach(prof, course)
    post = PostFactory.create(author=prof, course=course, body="Njoftim nga pedagogu")
    question = PostFactory.create(author=viewer, kind=Post.Kind.QUESTION, title="?", course=course)
    Answer.objects.create(question=question, author=prof, body="Përgjigje e pedagogut")
    Comment.objects.create(post=PostFactory.create(author=viewer), author=prof, body="Koment")
    UserFollow.objects.create(follower=prof, followed=viewer)
    Notification.objects.create(recipient=viewer, kind="FOLLOW", actor=prof)
    event = Event.objects.create(
        university=uni,
        organizer=prof,
        title="Seminar",
        location="A1",
        starts_at=timezone.now() + timedelta(days=1),
    )
    client.force_login(viewer)

    pages = {
        "feed": reverse("home") + "?tab=university",
        "post": reverse("post_detail", args=[post.pk]),
        "answer": reverse("post_detail", args=[question.pk]),
        "comment": reverse("post_detail", args=[Comment.objects.get().post_id]),
        "profile": reverse("profile", args=[prof.pk]),
        "search": reverse("search") + "?q=Leka",
        "followers": reverse("followers", args=[viewer.pk]),
        "notifications": reverse("notification_list"),
        "event": reverse("event_detail", args=[event.pk]),
        "course": reverse("course_detail", args=[course.pk]),
    }
    for name, url in pages.items():
        html = client.get(url).content.decode()
        assert BADGE in html, name
    profile = client.get(pages["profile"]).content.decode()
    assert "Prof. Dr. · FSHN" in profile  # tooltip with title and faculty
    assert "Përgjigjur nga një pedagog" in client.get(pages["answer"]).content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("state", ["student", "unverified", "revoked"])
def test_no_badge_for_non_verified(
    client: Client, viewer: User, uni: University, state: str
) -> None:
    if state == "student":
        author = UserFactory.create(university=uni)
    elif state == "unverified":
        author = unverified_professor(university=uni)
    else:
        author = professor(university=uni)
        ProfessorProfile.objects.filter(user=author).update(revoked_at=timezone.now())
    post = PostFactory.create(author=author)
    question = PostFactory.create(author=viewer, kind=Post.Kind.QUESTION, title="?")
    Answer.objects.create(question=question, author=author, body="x")
    client.force_login(viewer)

    for url in [
        reverse("post_detail", args=[post.pk]),
        reverse("post_detail", args=[question.pk]),
        reverse("profile", args=[author.pk]),
    ]:
        html = client.get(url).content.decode()
        assert BADGE not in html, url
        assert "Përgjigjur nga një pedagog" not in html


@pytest.mark.django_db
def test_no_badge_and_no_name_when_a_professor_asks_anonymously(
    client: Client, prof: User, viewer: User, uni: University
) -> None:
    question = PostFactory.create(
        author=prof, kind=Post.Kind.QUESTION, title="Pyetje anonime?", is_anonymous=True
    )
    Answer.objects.create(question=question, author=prof, body="Vetë-përgjigje")
    client.force_login(viewer)

    for url in [
        reverse("post_detail", args=[question.pk]),
        reverse("home") + "?tab=university",
        reverse("question_list"),
        reverse("search") + "?q=anonime",
    ]:
        html = client.get(url).content.decode()
        assert BADGE not in html, url
        assert "Arben Leka" not in html, url
        assert "Prof. Dr." not in html, url


@pytest.mark.django_db
def test_professors_cannot_verify_themselves_or_add_courses(
    client: Client, uni: University
) -> None:
    p = unverified_professor(university=uni)
    course = CourseFactory.create(university=uni)
    client.force_login(p)

    client.post(
        reverse("profile_edit"),
        {
            "display_name": "Unë",
            "academic_title": "PROF_DR",
            "verified_at": "2026-01-01 10:00",
            "revoked_at": "",
            "courses_taught": [course.pk],
        },
    )

    profile = ProfessorProfile.objects.get(user=p)
    assert profile.academic_title == "PROF_DR"  # their own description: allowed
    assert profile.verified_at is None
    assert not profile.courses_taught.exists()
    assert not User.objects.get(pk=p.pk).is_verified_professor


@pytest.mark.django_db
def test_students_cannot_get_a_professor_profile_from_the_form(
    client: Client, viewer: User
) -> None:
    client.force_login(viewer)

    client.post(
        reverse("profile_edit"),
        {"display_name": "X", "academic_title": "PROF_DR", "role": "PROFESSOR"},
    )

    assert not ProfessorProfile.objects.filter(user=viewer).exists()
    assert User.objects.get(pk=viewer.pk).role == User.Role.STUDENT
