import re

import pytest
from django.core import mail
from django.test import Client
from django.urls import reverse

from accounts.models import User
from social.models import CourseFollow, UserFollow
from tests.factories import (
    CourseFactory,
    FacultyFactory,
    UniversityDomainFactory,
    UniversityFactory,
    UserFactory,
    professor,
    teach,
    unverified_professor,
)
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def newbie(uni: University) -> User:
    return UserFactory.create(university=uni)  # onboarded_at is empty for new users


@pytest.mark.django_db
def test_new_student_lands_on_the_welcome_steps_after_verifying(client: Client) -> None:
    UniversityDomainFactory.create(domain="unitir.edu.al")
    client.post(
        reverse("account_signup"),
        {
            "display_name": "Ana",
            "email": "ana@unitir.edu.al",
            "password1": "Ndryshe-2026-x",
            "password2": "Ndryshe-2026-x",
        },
    )
    code = re.search(r"^ {4}(\S+)$", str(mail.outbox[-1].body), re.M).group(1)  # type: ignore[union-attr]

    response = client.post(reverse("account_email_verification_sent"), {"code": code}, follow=True)

    assert response.redirect_chain[-1][0] == reverse("onboarding", args=[1])
    assert "Hapi 1 nga 3" in response.content.decode()


@pytest.mark.django_db
def test_onboarded_users_go_straight_to_the_feed(client: Client, newbie: User) -> None:
    User.objects.filter(pk=newbie.pk).update(onboarded_at="2026-01-01T00:00Z")

    response = client.post(
        reverse("account_login"), {"login": newbie.email, "password": "correct-horse-battery"}
    )

    assert response["Location"] == reverse("home")


@pytest.mark.django_db
def test_full_flow(client: Client, newbie: User, uni: University) -> None:
    fac = FacultyFactory.create(university=uni)
    mine = CourseFactory.create(university=uni, faculty=fac, name="Algoritme")
    prof = professor(university=uni, display_name="Prof Algoritme")
    teach(prof, mine)
    classmate = UserFactory.create(university=uni, display_name="Shoku i Fakultetit", faculty=fac)
    client.force_login(newbie)

    client.post(
        reverse("onboarding", args=[1]),
        {"faculty": fac.pk, "study_program": "Informatikë", "year": 1},
    )
    page2 = client.get(reverse("onboarding", args=[2])).content.decode()
    assert "Algoritme" in page2
    client.post(reverse("onboarding", args=[2]), {"picked": [mine.pk]})
    page3 = client.get(reverse("onboarding", args=[3])).content.decode()
    assert "Prof Algoritme" in page3
    assert "Shoku i Fakultetit" in page3
    response = client.post(reverse("onboarding", args=[3]), {"picked": [prof.pk, classmate.pk]})

    newbie.refresh_from_db()
    assert response["Location"] == reverse("home")
    assert newbie.onboarded_at is not None
    assert newbie.student_profile.faculty == fac
    assert list(newbie.student_profile.enrolled_courses.all()) == [mine]
    assert CourseFollow.objects.filter(user=newbie, course=mine).exists()
    assert set(UserFollow.objects.filter(follower=newbie).values_list("followed", flat=True)) == {
        prof.pk,
        classmate.pk,
    }


@pytest.mark.django_db
def test_courses_of_other_universities_cannot_be_picked(client: Client, newbie: User) -> None:
    foreign = CourseFactory.create()
    client.force_login(newbie)

    assert foreign.name not in client.get(reverse("onboarding", args=[2])).content.decode()
    client.post(reverse("onboarding", args=[2]), {"picked": [foreign.pk]})

    assert not newbie.student_profile.enrolled_courses.exists()
    assert not CourseFollow.objects.exists()


@pytest.mark.django_db
def test_people_suggestions_are_safe(client: Client, newbie: User, uni: University) -> None:
    fac = FacultyFactory.create(university=uni)
    course = CourseFactory.create(university=uni)
    newbie.student_profile.faculty = fac
    newbie.student_profile.save()
    newbie.student_profile.enrolled_courses.add(course)
    fake = unverified_professor(university=uni, display_name="Jo i Verifikuar")
    teach(fake, course)
    elsewhere = UserFactory.create(
        university=UniversityFactory.create(), display_name="Universitet Tjetër"
    )
    elsewhere.student_profile.faculty = fac
    elsewhere.student_profile.save()
    UserFactory.create(university=uni, display_name="I Pezulluar", faculty=fac, is_active=False)
    client.force_login(newbie)

    html = client.get(reverse("onboarding", args=[3])).content.decode()

    assert "Jo i Verifikuar" not in html
    assert "Universitet Tjetër" not in html
    assert "I Pezulluar" not in html
    assert newbie.display_name not in html.split("<fieldset>")[1]


@pytest.mark.django_db
def test_skip_finishes_onboarding(client: Client, newbie: User) -> None:
    client.force_login(newbie)
    assert "Përfundo konfigurimin" in client.get(reverse("home")).content.decode()

    client.post(reverse("onboarding_skip"))

    newbie.refresh_from_db()
    assert newbie.onboarded_at is not None
    assert client.get(reverse("onboarding", args=[1]))["Location"] == reverse("home")
    assert "Përfundo konfigurimin" not in client.get(reverse("home")).content.decode()


@pytest.mark.django_db
def test_professors_and_admins_are_not_onboarded(client: Client, uni: University) -> None:
    for user in [professor(university=uni), UserFactory.create(role=User.Role.ADMIN)]:
        client.force_login(user)
        assert client.get(reverse("onboarding", args=[1]))["Location"] == reverse("home")


@pytest.mark.django_db
@pytest.mark.parametrize("step", [0, 4, 99])
def test_unknown_steps_are_404(client: Client, newbie: User, step: int) -> None:
    client.force_login(newbie)

    assert client.get(reverse("onboarding", args=[step])).status_code == 404
