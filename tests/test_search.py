import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from posts.models import Post
from tests.factories import CourseFactory, PostFactory, UniversityFactory, UserFactory
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def ana(uni: University) -> User:
    return UserFactory.create(university=uni)


def search(client: Client, q: str) -> str:
    return client.get(reverse("search"), {"q": q}).content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("query", ["ëndrra", "endrra", "ENDRRA", "çfarë", "cfare"])
def test_accents_are_optional(client: Client, ana: User, uni: University, query: str) -> None:
    PostFactory.create(
        author=UserFactory.create(university=uni), body="Çfarë do të thotë ëndrra në provim?"
    )
    client.force_login(ana)

    assert "Çfarë do të thotë ëndrra" in search(client, query)


@pytest.mark.django_db
def test_title_matches_rank_above_body_matches(client: Client, ana: User, uni: University) -> None:
    author = UserFactory.create(university=uni)
    PostFactory.create(author=author, body="diçka për integralet në fund", title="")
    PostFactory.create(
        author=author, kind=Post.Kind.QUESTION, title="Integralet e pacaktuara?", body="ndihmë"
    )
    client.force_login(ana)

    html = search(client, "integralet")

    assert html.index("Integralet e pacaktuara?") < html.index("diçka për integralet")


@pytest.mark.django_db
def test_search_never_shows_other_universities_posts(client: Client, ana: User) -> None:
    PostFactory.create(body="sekret i universitetit tjetër")
    client.force_login(ana)

    assert "sekret i universitetit tjetër" not in search(client, "sekret")


@pytest.mark.django_db
def test_search_skips_hidden_posts(client: Client, ana: User, uni: University) -> None:
    post = PostFactory.create(
        author=UserFactory.create(university=uni), body="fshehur", is_hidden=True
    )
    client.force_login(ana)

    assert f'id="post-{post.pk}"' not in search(client, "fshehur")


@pytest.mark.django_db
def test_searching_a_name_does_not_reveal_anonymous_questions(
    client: Client, ana: User, uni: University
) -> None:
    asker = UserFactory.create(university=uni, display_name="Gentiana Shehu")
    PostFactory.create(
        author=asker, kind=Post.Kind.QUESTION, title="Pyetje sekrete?", is_anonymous=True
    )
    client.force_login(ana)

    html = search(client, "Gentiana")

    assert "Gentiana Shehu" in html  # the person is found...
    assert "Pyetje sekrete?" not in html  # ...but not linked to her anonymous question


@pytest.mark.django_db
def test_people_and_courses_ignore_accents(client: Client, ana: User, uni: University) -> None:
    UserFactory.create(university=uni, display_name="Ëlira Çeliku")
    CourseFactory.create(university=uni, name="Gjuhë e Huaj", code="GJH101")
    client.force_login(ana)

    assert "Ëlira Çeliku" in search(client, "elira celiku")
    assert "Gjuhë e Huaj" in search(client, "gjuhe")
    assert "Gjuhë e Huaj" in search(client, "gjh101")


@pytest.mark.django_db
def test_editing_a_post_updates_the_index(client: Client, ana: User) -> None:
    post = PostFactory.create(author=ana, body="fjala e vjetër")
    post.body = "fjala e re kometa"
    post.save()
    client.force_login(ana)

    assert "kometa" in search(client, "kometa")


@pytest.mark.django_db
@pytest.mark.parametrize("q", ["", "   ", "'", '"', "a & | ! :*", "x" * 500, "<script>"])
def test_odd_queries_do_not_crash(client: Client, ana: User, q: str) -> None:
    client.force_login(ana)

    response = client.get(reverse("search"), {"q": q})

    assert response.status_code == 200
    assert "<script>" not in response.content.decode().split("</header>")[1]


@pytest.mark.django_db
def test_search_requires_login(client: Client) -> None:
    assert client.get(reverse("search"), {"q": "x"}).status_code == 302
