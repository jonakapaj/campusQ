"""Every allauth page people can reach must be ours (styled and in Albanian).

allauth ships no Albanian catalogue, so any page still rendered from its own
templates would show English in the middle of an Albanian UI.
"""

from collections.abc import Sequence
from pathlib import Path

import allauth
import pytest
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver

from tests.factories import UniversityFactory, UserFactory

ALLAUTH_TEMPLATES = str(Path(allauth.__file__).parent / "templates")


def _walk(patterns: Sequence[URLPattern | URLResolver], prefix: str) -> list[str]:
    paths = []
    for entry in patterns:
        if isinstance(entry, URLResolver):
            paths += _walk(entry.url_patterns, prefix + str(entry.pattern))
        elif isinstance(entry, URLPattern) and "<" not in str(entry.pattern):
            paths.append(prefix + str(entry.pattern))
    return paths


def allauth_paths() -> list[str]:
    accounts = [
        e
        for e in get_resolver().url_patterns
        if isinstance(e, URLResolver) and str(e.pattern) == "accounts/"
    ]
    return sorted(set(_walk(accounts[0].url_patterns, "/accounts/")))


def test_the_walker_finds_the_allauth_pages() -> None:
    paths = allauth_paths()
    # Guard against this test silently checking nothing.
    assert "/accounts/login/" in paths
    assert "/accounts/reauthenticate/" in paths
    assert len(paths) >= 10


@pytest.mark.django_db
@pytest.mark.parametrize("signed_in", [False, True])
def test_no_page_renders_an_allauth_template(client: Client, signed_in: bool) -> None:
    if signed_in:
        client.force_login(UserFactory.create(university=UniversityFactory.create()))
    offenders = []
    for path in allauth_paths():
        response = client.get(path, follow=True)
        for template in getattr(response, "templates", []):
            origin = getattr(template.origin, "name", "") or ""
            if origin.startswith(ALLAUTH_TEMPLATES) and template.name.endswith(".html"):
                offenders.append(f"{path} -> {template.name}")
    assert offenders == []
