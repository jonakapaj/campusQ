import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from core.ratelimit import hit
from moderation.models import Report
from posts.models import Post
from tests.factories import PostFactory, UniversityFactory, UserFactory
from universities.models import University


@pytest.fixture(autouse=True)
def _frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    # Keep every hit in one window, so a test can't straddle a window boundary.
    import types

    import core.ratelimit

    monkeypatch.setattr(core.ratelimit, "time", types.SimpleNamespace(time=lambda: 1.8e9))


def test_hit_counts_within_a_window() -> None:
    results = [hit("t", "u1", 3, 60) for _ in range(5)]

    assert results == [True, True, True, False, False]
    assert hit("t", "u2", 3, 60)  # another key has its own budget
    assert hit("other", "u1", 3, 60)  # and so does another scope


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def ana(uni: University) -> User:
    return UserFactory.create(university=uni)


@pytest.mark.django_db
def test_posting_is_limited_per_user(client: Client, ana: User, uni: University) -> None:
    client.force_login(ana)
    statuses = [
        client.post(reverse("post_create"), {"body": f"p{i}"}).status_code for i in range(11)
    ]

    assert statuses[:10] == [302] * 10
    assert statuses[10] == 429
    assert Post.objects.count() == 10
    other = Client()
    other.force_login(UserFactory.create(university=uni))
    assert other.post(reverse("post_create"), {"body": "x"}).status_code == 302


@pytest.mark.django_db
def test_questions_share_the_posting_budget(client: Client, ana: User) -> None:
    client.force_login(ana)
    for i in range(10):
        client.post(reverse("post_create"), {"body": f"p{i}"})

    response = client.post(reverse("question_create"), {"title": "?", "body": "x"})

    assert response.status_code == 429


@pytest.mark.django_db
def test_viewing_the_form_does_not_count(client: Client, ana: User) -> None:
    client.force_login(ana)
    for _ in range(20):
        client.get(reverse("post_create"))

    assert client.post(reverse("post_create"), {"body": "x"}).status_code == 302


@pytest.mark.django_db
def test_reporting_is_limited(client: Client, ana: User, uni: University) -> None:
    client.force_login(ana)
    posts = [PostFactory.create(author=UserFactory.create(university=uni)) for _ in range(11)]

    statuses = [
        client.post(reverse("report", args=["post", p.pk]), {"reason": "SPAM"}).status_code
        for p in posts
    ]

    assert statuses[-1] == 429
    assert Report.objects.count() == 10


@pytest.mark.django_db
def test_429_page_is_in_albanian(client: Client, ana: User) -> None:
    client.force_login(ana)
    for i in range(10):
        client.post(reverse("post_create"), {"body": f"p{i}"})

    html = client.post(reverse("post_create"), {"body": "x"}).content.decode()

    assert "Ngadalëso pak" in html
