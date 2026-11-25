"""The design system: one set of components, current section marked, no ad-hoc colours."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse

from tests.factories import UniversityFactory, UserFactory

TEMPLATE_DIRS = [
    "accounts",
    "core",
    "events",
    "moderation",
    "notifications",
    "posts",
    "social",
    "universities",
    "templates",
]


def all_templates() -> list[Path]:
    base = Path(settings.BASE_DIR)
    return [p for d in TEMPLATE_DIRS for p in (base / d).rglob("*.html")]


def test_templates_use_tokens_not_raw_greys_or_reds() -> None:
    # Raw stone-*/red-* and hand-written dark: variants bypass the tokens (and dark mode).
    offenders = []
    for path in all_templates():
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if re.search(r"\b(?:bg|text|border|ring)-(?:stone|red)-\d{2,3}\b", line):
                offenders.append(f"{path.name}:{n}")
    assert offenders == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("url_name", "section"),
    [
        ("home", "Kreu"),
        ("question_list", "Pyetjet"),
        ("search", "Kërko"),
        ("university_list", "Universitetet"),
    ],
)
def test_bottom_nav_marks_the_current_section(client: Client, url_name: str, section: str) -> None:
    client.force_login(UserFactory.create(university=UniversityFactory.create()))

    html = client.get(reverse(url_name)).content.decode()
    nav = html.split('class="fixed inset-x-0 bottom-0')[1].split("</nav>")[0]

    current = re.findall(
        r'aria-current="page"><span aria-hidden="true" class="text-lg">[^<]+</span>([^<]+)</a>', nav
    )
    assert current == [section]


@pytest.mark.django_db
def test_own_profile_is_marked_but_others_are_not(client: Client) -> None:
    uni = UniversityFactory.create()
    ana = UserFactory.create(university=uni)
    other = UserFactory.create(university=uni)
    client.force_login(ana)

    own = client.get(reverse("profile", args=[ana.pk])).content.decode()
    theirs = client.get(reverse("profile", args=[other.pk])).content.decode()

    assert own.count('aria-current="page"') == 1
    assert 'aria-current="page"' not in theirs


@pytest.mark.django_db
def test_no_template_syntax_leaks_onto_pages(client: Client) -> None:
    # Django's {# #} comments are single-line only; a multi-line one renders as text.
    from core.images import post_image_variants
    from posts.models import PostImage
    from tests.factories import PostFactory
    from tests.images import png

    uni = UniversityFactory.create()
    ana = UserFactory.create(university=uni)
    post = PostFactory.create(author=ana)
    full, thumb = post_image_variants(png())
    PostImage.objects.create(post=post, image=full, thumbnail=thumb)
    client.force_login(ana)

    for url in [
        reverse("home") + "?tab=university",
        reverse("post_detail", args=[post.pk]),
        reverse("question_list"),
        reverse("profile", args=[ana.pk]),
        reverse("university_detail", args=[uni.pk]),
        reverse("notification_list"),
    ]:
        html = client.get(url).content.decode()
        for token in ("{#", "#}", "{%", "{{"):
            assert token not in html, (url, token)


def test_no_multiline_hash_comments_in_templates() -> None:
    offenders = [
        f"{p.name}:{n}"
        for p in all_templates()
        for n, line in enumerate(p.read_text().splitlines(), 1)
        if "{#" in line and "#}" not in line
    ]
    assert offenders == []


@pytest.mark.django_db
def test_pages_have_a_skip_link_and_main_landmark(client: Client) -> None:
    client.force_login(UserFactory.create(university=UniversityFactory.create()))

    html = client.get(reverse("home")).content.decode()

    assert 'href="#main"' in html
    assert "Kalo te përmbajtja" in html
    assert '<main id="main"' in html


@pytest.mark.django_db
def test_viewport_lets_the_keyboard_resize_the_page(client: Client) -> None:
    html = client.get(reverse("home")).content.decode()

    assert "interactive-widget=resizes-content" in html


@pytest.mark.django_db
def test_form_errors_have_an_alert_slot_linked_to_the_field(client: Client) -> None:
    client.force_login(UserFactory.create(university=UniversityFactory.create()))

    html = client.post(reverse("question_create"), {"title": "", "body": ""}).content.decode()

    assert 'id="id_title_error" class="field-error" role="alert">' in html
    assert 'aria-invalid="true"' in html
    assert "Kjo fushë është e detyrueshme" in html or "Shkruaj pyetjen" in html
