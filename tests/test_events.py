from datetime import datetime, timedelta

import pytest
from django.db import IntegrityError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from events.models import Event, EventAttendance
from tests.factories import UniversityFactory, UserFactory
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def ana(uni: University) -> User:
    return UserFactory.create(university=uni)


def local(dt: datetime) -> str:
    return timezone.localtime(dt).strftime("%Y-%m-%dT%H:%M")


def make_event(organizer: User, **kw: object) -> Event:
    assert organizer.university is not None
    defaults: dict[str, object] = {
        "title": "Hackathon UT",
        "location": "Salla 101",
        "starts_at": timezone.now() + timedelta(days=3),
    }
    return Event.objects.create(
        organizer=organizer, university=organizer.university, **{**defaults, **kw}
    )


@pytest.mark.django_db
def test_create_event(client: Client, ana: User, uni: University) -> None:
    client.force_login(ana)
    start = timezone.now() + timedelta(days=2)

    response = client.post(
        reverse("event_create"),
        {
            "title": "Takim i Klubit të Informatikës",
            "association": "Klubi i Informatikës",
            "starts_at": local(start),
            "location": "Salla 3",
            "university": UniversityFactory.create().pk,  # ignored
        },
    )

    event = Event.objects.get()
    assert response.status_code == 302
    assert event.university == uni
    assert event.organizer == ana
    assert EventAttendance.objects.filter(user=ana, event=event).exists()  # organizer goes


@pytest.mark.django_db
@pytest.mark.parametrize("days", [-1, 400])
def test_event_date_must_be_reasonable(client: Client, ana: User, days: int) -> None:
    client.force_login(ana)

    client.post(
        reverse("event_create"),
        {
            "title": "x",
            "location": "y",
            "starts_at": local(timezone.now() + timedelta(days=days)),
        },
    )

    assert not Event.objects.exists()


@pytest.mark.django_db
def test_end_must_be_after_start(client: Client, ana: User) -> None:
    client.force_login(ana)
    start = timezone.now() + timedelta(days=2)

    client.post(
        reverse("event_create"),
        {
            "title": "x",
            "location": "y",
            "starts_at": local(start),
            "ends_at": local(start - timedelta(hours=1)),
        },
    )

    assert not Event.objects.exists()


def test_database_rejects_end_before_start(db: None) -> None:
    ana = UserFactory.create(university=UniversityFactory.create())
    start = timezone.now() + timedelta(days=1)
    with pytest.raises(IntegrityError):
        make_event(ana, starts_at=start, ends_at=start - timedelta(hours=1))


@pytest.mark.django_db
def test_events_are_scoped_to_the_university(client: Client, ana: User) -> None:
    elsewhere = make_event(
        UserFactory.create(university=UniversityFactory.create()), title="Ngjarje diku tjetër"
    )
    client.force_login(ana)

    assert "Ngjarje diku tjetër" not in client.get(reverse("event_list")).content.decode()
    assert client.get(reverse("event_detail", args=[elsewhere.pk])).status_code == 404
    assert (
        client.post(reverse("event_attend", args=[elsewhere.pk]), {"going": "1"}).status_code == 404
    )


@pytest.mark.django_db
def test_list_shows_upcoming_only_in_order(client: Client, ana: User) -> None:
    make_event(ana, title="Pas një jave", starts_at=timezone.now() + timedelta(days=7))
    make_event(ana, title="Nesër", starts_at=timezone.now() + timedelta(days=1))
    make_event(ana, title="Javën e kaluar", starts_at=timezone.now() - timedelta(days=7))
    client.force_login(ana)

    html = client.get(reverse("event_list")).content.decode()

    assert html.index("Nesër") < html.index("Pas një jave")
    assert "Javën e kaluar" not in html


@pytest.mark.django_db
def test_going_toggle(client: Client, ana: User, uni: University) -> None:
    event = make_event(UserFactory.create(university=uni))
    client.force_login(ana)
    url = reverse("event_attend", args=[event.pk])

    client.post(url, {"going": "1"})
    client.post(url, {"going": "1"})
    assert EventAttendance.objects.filter(event=event).count() == 1
    response = client.post(url, {"going": "0"}, headers={"HX-Request": "true"})
    assert not EventAttendance.objects.exists()
    assert "<html" not in response.content.decode()


@pytest.mark.django_db
def test_only_organizer_or_admin_can_delete(client: Client, ana: User, uni: University) -> None:
    event = make_event(ana)
    client.force_login(UserFactory.create(university=uni))
    assert client.post(reverse("event_delete", args=[event.pk])).status_code == 404

    client.force_login(UserFactory.create(role=User.Role.ADMIN))
    client.post(reverse("event_delete", args=[event.pk]))
    assert not Event.objects.exists()


@pytest.mark.django_db
def test_feed_shows_the_next_events(client: Client, ana: User) -> None:
    make_event(ana, title="Konferenca e Shkencës")
    client.force_login(ana)

    html = client.get(reverse("home")).content.decode()

    assert "Konferenca e Shkencës" in html


@pytest.mark.django_db
def test_creating_events_is_rate_limited(client: Client, ana: User) -> None:
    client.force_login(ana)
    start = local(timezone.now() + timedelta(days=2))
    statuses = [
        client.post(
            reverse("event_create"), {"title": f"e{i}", "location": "y", "starts_at": start}
        ).status_code
        for i in range(6)
    ]

    assert statuses[-1] == 429
