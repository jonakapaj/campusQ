import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from tests.factories import CourseFactory, PostFactory, UniversityFactory, UserFactory
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def ana(uni: University) -> User:
    return UserFactory.create(university=uni)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("url_name", "text", "action"),
    [
        ("question_list", "Ende pa pyetje këtu", "question_create"),
        ("event_list", "Nuk ka ngjarje të ardhshme", "event_create"),
        ("notification_list", "Ende pa njoftime", "question_create"),
    ],
)
def test_empty_lists_offer_a_next_step(
    client: Client, ana: User, url_name: str, text: str, action: str
) -> None:
    client.force_login(ana)

    html = client.get(reverse(url_name)).content.decode()

    assert 'class="empty-state mt-4"' in html
    assert text in html
    assert reverse(action) in html.split('class="empty-state mt-4"')[1]


@pytest.mark.django_db
def test_empty_following_feed_points_to_courses(client: Client, ana: User, uni: University) -> None:
    client.force_login(ana)

    html = client.get(reverse("home") + "?tab=following").content.decode()

    assert "Ndiq një lëndë ose një shok kursi" in html
    assert reverse("university_detail", args=[uni.pk]) in html.split('class="empty-state mt-4"')[1]


@pytest.mark.django_db
def test_empty_course_offers_posting_in_that_course(
    client: Client, ana: User, uni: University
) -> None:
    course = CourseFactory.create(university=uni)
    client.force_login(ana)

    html = client.get(reverse("course_detail", args=[course.pk])).content.decode()

    assert (
        f"{reverse('post_create')}?course={course.pk}" in html.split('class="empty-state mt-4"')[1]
    )


@pytest.mark.django_db
def test_no_comments_note_disappears_with_the_first_htmx_comment(client: Client, ana: User) -> None:
    post = PostFactory.create(author=ana)
    client.force_login(ana)
    assert 'id="no-comments"' in client.get(reverse("post_detail", args=[post.pk])).content.decode()

    response = client.post(
        reverse("comment_create", args=[post.pk]),
        {"body": "E para!"},
        headers={"HX-Request": "true"},
    )

    assert '<li id="no-comments" hx-swap-oob="delete">' in response.content.decode()


@pytest.mark.django_db
def test_search_without_results_suggests_trying_again(client: Client, ana: User) -> None:
    client.force_login(ana)

    html = client.get(reverse("search"), {"q": "zzzqqq"}).content.decode()

    assert "Provo fjalë të tjera" in html
