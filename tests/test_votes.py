import pytest
from django.db import IntegrityError
from django.test import Client
from django.urls import reverse

from accounts.models import User
from posts.models import Answer, AnswerVote, Post
from tests.factories import PostFactory, UniversityFactory, UserFactory
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def question(uni: University) -> Post:
    return PostFactory.create(
        author=UserFactory.create(university=uni), kind=Post.Kind.QUESTION, title="Pyetje?"
    )


@pytest.fixture
def answer(question: Post, uni: University) -> Answer:
    return Answer.objects.create(
        question=question, author=UserFactory.create(university=uni), body="përgjigje"
    )


@pytest.fixture
def voter(uni: University) -> User:
    return UserFactory.create(university=uni)


def vote(client: Client, answer: Answer, value: str) -> int:
    return client.post(reverse("answer_vote", args=[answer.pk]), {"value": value}).status_code


@pytest.mark.django_db
def test_up_down_and_clear(client: Client, answer: Answer, voter: User) -> None:
    client.force_login(voter)

    vote(client, answer, "1")
    assert AnswerVote.objects.get().value == 1
    vote(client, answer, "-1")  # switching keeps one row
    assert AnswerVote.objects.get().value == -1
    vote(client, answer, "0")
    assert not AnswerVote.objects.exists()


@pytest.mark.django_db
def test_cannot_vote_on_own_answer(client: Client, answer: Answer) -> None:
    client.force_login(answer.author)

    assert vote(client, answer, "1") == 404
    assert not AnswerVote.objects.exists()


@pytest.mark.django_db
def test_value_cannot_be_inflated(client: Client, answer: Answer, voter: User) -> None:
    client.force_login(voter)

    vote(client, answer, "100")

    assert not AnswerVote.objects.exists()


def test_database_rejects_other_values(db: None) -> None:
    answer = Answer.objects.create(
        question=PostFactory.create(kind=Post.Kind.QUESTION, title="?"),
        author=UserFactory.create(),
        body="a",
    )
    with pytest.raises(IntegrityError):
        AnswerVote.objects.create(user=UserFactory.create(), answer=answer, value=5)


@pytest.mark.django_db
def test_other_university_cannot_vote(client: Client, answer: Answer) -> None:
    client.force_login(UserFactory.create(university=UniversityFactory.create()))

    assert vote(client, answer, "1") == 404


@pytest.mark.django_db
def test_answers_are_sorted_by_score_after_accepted(
    client: Client, question: Post, uni: University
) -> None:
    low = Answer.objects.create(
        question=question, author=UserFactory.create(university=uni), body="pak-e-dobishme"
    )
    high = Answer.objects.create(
        question=question, author=UserFactory.create(university=uni), body="shume-e-dobishme"
    )
    for _ in range(3):
        AnswerVote.objects.create(user=UserFactory.create(university=uni), answer=high, value=1)
    AnswerVote.objects.create(user=UserFactory.create(university=uni), answer=low, value=-1)
    client.force_login(UserFactory.create(university=uni))

    html = client.get(reverse("post_detail", args=[question.pk])).content.decode()

    assert html.index("shume-e-dobishme") < html.index("pak-e-dobishme")
    assert '<span class="min-w-6 text-center font-medium" data-count>3</span>' in html
    assert '<span class="min-w-6 text-center font-medium" data-count>-1</span>' in html


@pytest.mark.django_db
def test_htmx_vote_returns_the_widget(client: Client, answer: Answer, voter: User) -> None:
    client.force_login(voter)

    response = client.post(
        reverse("answer_vote", args=[answer.pk]), {"value": "1"}, headers={"HX-Request": "true"}
    )

    html = response.content.decode()
    assert f'id="vote-{answer.pk}"' in html
    assert 'aria-pressed="true"' in html
    assert "<html" not in html
