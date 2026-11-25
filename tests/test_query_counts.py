"""Pages must use a fixed number of queries, however much data they show."""

from collections.abc import Callable

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from core.images import process_image
from notifications.models import Notification
from posts.models import Answer, AnswerVote, Comment, Post, PostImage
from social.models import CourseFollow, UserFollow
from tests.factories import (
    CourseFactory,
    PostFactory,
    UniversityFactory,
    UserFactory,
    professor,
    teach,
)
from tests.images import png
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def ana(uni: University) -> User:
    return UserFactory.create(university=uni)


def queries(client: Client, url: str) -> int:
    client.get(url)  # warm up session/auth
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200
    return len(ctx)


def assert_flat(client: Client, url: Callable[[], str], grow: Callable[[], None]) -> None:
    before = queries(client, url())
    grow()
    after = queries(client, url())
    assert after == before, f"{after} queries after adding data, {before} before"


@pytest.mark.django_db
def test_question_list(client: Client, ana: User, uni: University) -> None:
    client.force_login(ana)

    def grow() -> None:
        for _ in range(8):
            author = professor(university=uni)
            q = PostFactory.create(
                author=author,
                kind=Post.Kind.QUESTION,
                title="?",
                course=CourseFactory.create(university=uni),
            )
            Answer.objects.create(question=q, author=UserFactory.create(university=uni), body="a")
            PostImage.objects.create(post=q, image=process_image(png()))

    grow()
    assert_flat(client, lambda: reverse("question_list"), grow)
    assert_flat(client, lambda: reverse("question_list") + "?show=unanswered", grow)


@pytest.mark.django_db
def test_question_page(client: Client, ana: User, uni: University) -> None:
    course = CourseFactory.create(university=uni)
    question = PostFactory.create(author=ana, kind=Post.Kind.QUESTION, title="?", course=course)
    client.force_login(ana)

    def grow() -> None:
        for _ in range(8):
            prof = professor(university=uni)
            teach(prof, course)
            a = Answer.objects.create(
                question=question, author=prof, body="a", is_endorsed=True, endorsed_by=prof
            )
            AnswerVote.objects.create(user=UserFactory.create(university=uni), answer=a, value=1)

    grow()
    assert_flat(client, lambda: reverse("post_detail", args=[question.pk]), grow)


@pytest.mark.django_db
def test_post_page_with_comments(client: Client, ana: User, uni: University) -> None:
    post = PostFactory.create(author=ana)
    client.force_login(ana)

    def grow() -> None:
        for _ in range(8):
            Comment.objects.create(post=post, author=professor(university=uni), body="c")

    grow()
    assert_flat(client, lambda: reverse("post_detail", args=[post.pk]), grow)


@pytest.mark.django_db
def test_profile(client: Client, ana: User, uni: University) -> None:
    person = professor(university=uni)
    client.force_login(ana)

    def grow() -> None:
        for _ in range(8):
            UserFollow.objects.create(follower=UserFactory.create(university=uni), followed=person)
            post = PostFactory.create(author=person)
            question = PostFactory.create(author=person, kind=Post.Kind.QUESTION, title="?")
            Answer.objects.create(question=question, author=person, body="a")
            PostImage.objects.create(post=post, image=process_image(png()))
            teach(person, CourseFactory.create(university=uni))
            Comment.objects.create(post=post, author=ana, body="c")

    grow()  # like the other pages: measure with some data, then with much more
    assert_flat(client, lambda: reverse("profile", args=[person.pk]), grow)


@pytest.mark.django_db
def test_notifications(client: Client, ana: User, uni: University) -> None:
    client.force_login(ana)

    def grow() -> None:
        for _ in range(8):
            actor = professor(university=uni)
            post = PostFactory.create(author=ana)
            Notification.objects.create(recipient=ana, kind="COMMENT", actor=actor, post=post)
            Notification.objects.create(recipient=ana, kind="FOLLOW", actor=actor)

    grow()
    assert_flat(client, lambda: reverse("notification_list"), grow)


@pytest.mark.django_db
def test_followers_and_course_pages(client: Client, ana: User, uni: University) -> None:
    course = CourseFactory.create(university=uni)
    client.force_login(ana)

    def grow() -> None:
        for _ in range(8):
            p = professor(university=uni)
            teach(p, course)
            UserFollow.objects.create(follower=p, followed=ana)
            CourseFollow.objects.create(user=p, course=course)
            PostFactory.create(author=p, course=course)

    grow()
    assert_flat(client, lambda: reverse("followers", args=[ana.pk]), grow)
    assert_flat(client, lambda: reverse("course_detail", args=[course.pk]), grow)
