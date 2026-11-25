import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from posts.models import Post
from tests.factories import PostFactory, UniversityFactory, UserFactory
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def ana(uni: University) -> User:
    return UserFactory.create(university=uni)


def question(author: User, title: str, **kw: object) -> Post:
    return PostFactory.create(author=author, kind=Post.Kind.QUESTION, title=title, **kw)


def similar(client: Client, title: str) -> str:
    return client.get(reverse("similar_questions"), {"title": title}).content.decode()


@pytest.mark.django_db
def test_finds_similar_titles_ignoring_accents_and_typos(
    client: Client, ana: User, uni: University
) -> None:
    question(UserFactory.create(university=uni), "Si zgjidhet integrali i pacaktuar?")
    question(UserFactory.create(university=uni), "Kur është provimi i fizikës?")
    client.force_login(ana)

    html = similar(client, "si zgjidhet integrali pacaktuar")

    assert "Si zgjidhet integrali i pacaktuar?" in html
    assert "provimi i fizikës" not in html
    assert "Si zgjidhet integrali" in similar(client, "integrali i pacaktuar si zgjidhët")


@pytest.mark.django_db
def test_short_input_returns_nothing(client: Client, ana: User, uni: University) -> None:
    question(UserFactory.create(university=uni), "Si?")
    client.force_login(ana)

    assert similar(client, "Si").strip() == ""


@pytest.mark.django_db
def test_only_questions_you_can_see(client: Client, ana: User, uni: University) -> None:
    question(
        UserFactory.create(university=UniversityFactory.create()),
        "Si zgjidhet integrali i pacaktuar?",
    )  # other university
    question(UserFactory.create(university=uni), "Si zgjidhet integrali i caktuar?", is_hidden=True)
    PostFactory.create(
        author=UserFactory.create(university=uni), body="Si zgjidhet integrali i pacaktuar?"
    )  # a post, not a question
    client.force_login(ana)

    assert similar(client, "Si zgjidhet integrali i pacaktuar").strip() == ""


@pytest.mark.django_db
def test_anonymous_similar_questions_show_no_author(
    client: Client, ana: User, uni: University
) -> None:
    asker = UserFactory.create(university=uni, display_name="Fshehtë Fshehtësi")
    question(asker, "Si zgjidhet integrali i pacaktuar?", is_anonymous=True)
    client.force_login(ana)

    html = similar(client, "Si zgjidhet integrali i pacaktuar")

    assert "Si zgjidhet integrali" in html
    assert "Fshehtë" not in html


@pytest.mark.django_db
def test_question_form_wires_up_the_lookup(client: Client, ana: User) -> None:
    client.force_login(ana)

    html = client.get(reverse("question_create")).content.decode()

    assert f'hx-get="{reverse("similar_questions")}"' in html
    assert 'id="similar-questions"' in html


def test_strip_accents() -> None:
    from core.text import strip_accents

    assert strip_accents("Çfarë ËNDRRE") == "Cfare ENDRRE"
