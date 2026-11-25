import pytest
from django.test import Client
from django.urls import reverse


@pytest.mark.django_db
def test_healthz(client: Client) -> None:
    response = client.get(reverse("healthz"))

    assert response.status_code == 200
    assert response.content == b"ok"


def test_admin_url_comes_from_settings(settings: pytest.FixtureRequest) -> None:
    from django.conf import settings as dj

    assert reverse("admin:index") == "/" + dj.ADMIN_URL
