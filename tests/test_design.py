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
