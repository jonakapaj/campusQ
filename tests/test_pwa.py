import json
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse

from tests.factories import UserFactory


def test_manifest_is_valid_and_icons_exist() -> None:
    static = Path(settings.BASE_DIR) / "static"
    manifest = json.loads((static / "manifest.webmanifest").read_text())

    assert manifest["start_url"] == "/"
    assert manifest["lang"] == "sq"
    for icon in manifest["icons"]:
        assert (static / icon["src"].removeprefix("/static/")).is_file()
    assert any(i.get("purpose") == "maskable" for i in manifest["icons"])


@pytest.mark.django_db
def test_service_worker_is_served_from_the_root(client: Client) -> None:
    response = client.get("/sw.js")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/javascript")
    assert response["Cache-Control"] == "no-cache"


def test_service_worker_never_caches_pages() -> None:
    source = (Path(settings.BASE_DIR) / "static/js/sw.js").read_text()

    # Navigations go to the network; only /static/ and the offline page are cached.
    assert 'request.mode === "navigate"' in source
    assert "cache.put(request" in source
    assert source.index("cache.put(request") > source.index('url.pathname.startsWith("/static/")')
    assert 'credentials: "omit"' in source


@pytest.mark.django_db
def test_offline_page_has_nothing_personal(client: Client) -> None:
    user = UserFactory.create(display_name="Ana Privat")
    client.force_login(user)

    html = client.get(reverse("offline")).content.decode()

    assert "Ana Privat" not in html
    assert "csrfmiddlewaretoken" not in html
    assert "X-CSRFToken" not in html
    assert "Je jashtë linje" in html


@pytest.mark.django_db
def test_service_worker_registers_only_outside_debug(
    client: Client, settings: pytest.FixtureRequest
) -> None:
    settings.DEBUG = False  # type: ignore[attr-defined]
    assert "data-service-worker" in client.get(reverse("home")).content.decode()
    settings.DEBUG = True  # type: ignore[attr-defined]
    assert "data-service-worker" not in client.get(reverse("home")).content.decode()


@pytest.mark.django_db
def test_pages_link_the_manifest(client: Client) -> None:
    html = client.get(reverse("home")).content.decode()

    assert 'rel="manifest"' in html
    assert 'name="theme-color"' in html


@pytest.mark.django_db
def test_favicon_redirects_to_the_app_icon(client: Client) -> None:
    response = client.get("/favicon.ico")

    assert response.status_code == 302
    assert response["Location"].endswith("icons/icon-192.png")
