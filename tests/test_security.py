import re

import pytest
from allauth.account.models import EmailAddress
from django.core import mail
from django.test import Client
from django.urls import reverse

from accounts.models import User
from core.images import process_image
from posts.models import Post, PostImage
from tests.factories import CourseFactory, PostFactory, UniversityFactory, UserFactory
from tests.images import png
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def ana(uni: University) -> User:
    return UserFactory.create(university=uni)


# --- Email change is off ------------------------------------------------------


@pytest.mark.django_db
def test_email_management_page_is_switched_off(client: Client, ana: User) -> None:
    client.force_login(ana)

    get = client.get("/accounts/email/")
    post = client.post(
        "/accounts/email/", {"action_add": "", "email": "ana@other-uni.edu.al"}, follow=True
    )

    assert get.status_code == 302
    assert get["Location"] == reverse("profile_edit")
    assert post.status_code == 200
    assert list(EmailAddress.objects.filter(user=ana).values_list("email", flat=True)) == [
        ana.email
    ]
    assert not mail.outbox


# --- Caching ------------------------------------------------------------------


@pytest.mark.django_db
def test_signed_in_pages_are_not_stored(client: Client, ana: User) -> None:
    post = PostFactory.create(author=ana, kind=Post.Kind.QUESTION, title="?", is_anonymous=True)
    client.force_login(ana)

    for url in [
        reverse("home"),
        reverse("post_detail", args=[post.pk]),
        reverse("notification_list"),
        reverse("profile", args=[ana.pk]),
    ]:
        assert client.get(url)["Cache-Control"] == "no-store", url


@pytest.mark.django_db
def test_media_keeps_its_private_cache_header(client: Client, ana: User) -> None:
    image = PostImage.objects.create(
        post=PostFactory.create(author=ana), image=process_image(png())
    )
    client.force_login(ana)

    assert client.get(image.image.url)["Cache-Control"] == "private, max-age=86400"


@pytest.mark.django_db
def test_public_landing_page_is_not_forced_no_store(client: Client) -> None:
    assert "Cache-Control" not in client.get(reverse("home"))


# --- Request size --------------------------------------------------------------


@pytest.mark.django_db
def test_oversized_requests_are_refused_before_parsing(
    client: Client, ana: User, settings: pytest.FixtureRequest
) -> None:
    settings.MAX_REQUEST_BYTES = 1000  # type: ignore[attr-defined]
    client.force_login(ana)

    response = client.post(reverse("post_create"), {"body": "x" * 5000})

    assert response.status_code == 413
    assert not Post.objects.exists()


# --- Content-Security-Policy ----------------------------------------------------


@pytest.mark.django_db
def test_csp_header_is_strict(client: Client) -> None:
    policy = client.get(reverse("home"))["Content-Security-Policy"]

    assert "script-src 'self'" in policy
    assert "style-src 'self'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "object-src 'none'" in policy
    assert "unsafe-inline" not in policy
    assert "unsafe-eval" not in policy


@pytest.mark.django_db
def test_htmx_is_configured_for_csp(client: Client) -> None:
    html = client.get(reverse("home")).content.decode()

    assert '"includeIndicatorStyles": false' in html
    assert '"allowEval": false' in html


INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)(?![^>]*application/(?:ld\+)?json)[^>]*>")
INLINE_STYLE = re.compile(r"<style\b|\sstyle=")
INLINE_HANDLER = re.compile(r"\son[a-z]+=")


@pytest.mark.django_db
def test_pages_have_no_inline_scripts_styles_or_handlers(
    client: Client, ana: User, uni: University
) -> None:
    course = CourseFactory.create(university=uni)
    post = PostFactory.create(author=UserFactory.create(university=uni), course=course)
    question = PostFactory.create(author=ana, kind=Post.Kind.QUESTION, title="?", course=course)
    pages = [reverse("home")]
    client.force_login(ana)
    pages += [
        reverse("home"),
        reverse("question_list"),
        reverse("question_create"),
        reverse("post_create"),
        reverse("post_detail", args=[post.pk]),
        reverse("post_detail", args=[question.pk]),
        reverse("profile", args=[ana.pk]),
        reverse("profile_edit"),
        reverse("notification_list"),
        reverse("search") + "?q=x",
        reverse("university_detail", args=[uni.pk]),
        reverse("course_detail", args=[course.pk]),
        reverse("event_list"),
        reverse("event_create"),
        reverse("delete_account"),
    ]
    for url in pages:
        html = client.get(url).content.decode()
        assert not INLINE_SCRIPT.search(html), url
        assert not INLINE_STYLE.search(html), url
        assert not INLINE_HANDLER.search(html), url


# --- Auth rate limits and enumeration -------------------------------------------


@pytest.mark.django_db
def test_repeated_failed_logins_lock_the_account_for_a_while(client: Client, ana: User) -> None:
    for _ in range(5):
        client.post(reverse("account_login"), {"login": ana.email, "password": "wrong"})

    client.post(reverse("account_login"), {"login": ana.email, "password": "correct-horse-battery"})

    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_password_reset_is_rate_limited_per_address(client: Client, ana: User) -> None:
    statuses = [
        client.post(reverse("account_reset_password"), {"email": ana.email}).status_code
        for _ in range(7)
    ]

    assert 429 in statuses
    assert len(mail.outbox) <= 5


@pytest.mark.django_db
def test_password_reset_does_not_reveal_whether_an_account_exists(
    client: Client, ana: User
) -> None:
    known = client.post(reverse("account_reset_password"), {"email": ana.email}, follow=True)
    unknown = client.post(
        reverse("account_reset_password"), {"email": "nobody@unitir.edu.al"}, follow=True
    )

    assert known.redirect_chain == unknown.redirect_chain

    def strip_tokens(html: str) -> str:  # CSRF tokens differ per response
        return re.sub(r"[A-Za-z0-9]{64}", "", html)

    assert strip_tokens(known.content.decode()) == strip_tokens(unknown.content.decode())


@pytest.mark.django_db
def test_signup_is_rate_limited_per_ip(client: Client) -> None:
    statuses = [
        client.post(reverse("account_signup"), {"email": f"s{i}@unitir.edu.al"}).status_code
        for i in range(21)
    ]

    assert statuses[-1] == 429
