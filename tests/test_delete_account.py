import pytest
from allauth.account.models import EmailAddress
from django.core.files.storage import default_storage
from django.test import Client
from django.urls import reverse

from accounts.models import ProfessorRequest, User
from core.images import process_image
from moderation.models import Report
from posts.models import Answer, AnswerVote, Comment, Post, PostImage, PostReaction
from social.models import CourseFollow, UserFollow
from tests.factories import CourseFactory, PostFactory, UniversityFactory, UserFactory
from tests.images import png
from universities.models import University

PASSWORD = "correct-horse-battery"


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def ana(uni: University) -> User:
    return UserFactory.create(university=uni)


def delete(client: Client, password: str = PASSWORD, confirm: bool = True) -> int:
    data = {"password": password, **({"confirm": "on"} if confirm else {})}
    return client.post(reverse("delete_account"), data).status_code


@pytest.mark.django_db
def test_wrong_password_keeps_the_account(client: Client, ana: User) -> None:
    client.force_login(ana)

    assert delete(client, "wrong") == 200
    assert User.objects.filter(pk=ana.pk).exists()


@pytest.mark.django_db
def test_must_confirm(client: Client, ana: User) -> None:
    client.force_login(ana)

    delete(client, confirm=False)

    assert User.objects.filter(pk=ana.pk).exists()


@pytest.mark.django_db
def test_deleting_removes_all_their_data_and_files(
    client: Client, ana: User, uni: University
) -> None:
    other = UserFactory.create(university=uni)
    ana.avatar = process_image(png(), square=256)
    ana.save()
    post = PostFactory.create(author=ana)
    image = PostImage.objects.create(post=post, image=process_image(png()))
    question = PostFactory.create(author=ana, kind=Post.Kind.QUESTION, title="?", is_anonymous=True)
    others_post = PostFactory.create(author=other)
    others_q = PostFactory.create(author=other, kind=Post.Kind.QUESTION, title="?")
    Comment.objects.create(post=others_post, author=ana, body="c")
    answer = Answer.objects.create(question=others_q, author=ana, body="a")
    PostReaction.objects.create(user=ana, post=others_post)
    AnswerVote.objects.create(
        user=ana, answer=Answer.objects.create(question=others_q, author=other, body="b"), value=1
    )
    UserFollow.objects.create(follower=ana, followed=other)
    UserFollow.objects.create(follower=other, followed=ana)
    CourseFollow.objects.create(user=ana, course=CourseFactory.create(university=uni))
    ProfessorRequest.objects.create(user=ana, title="t", message="m")
    Report.objects.create(reporter=ana, post=others_post, reason="SPAM")
    files = [ana.avatar.name, image.image.name]
    client.force_login(ana)

    assert delete(client) == 302

    assert not User.objects.filter(pk=ana.pk).exists()
    assert not EmailAddress.objects.filter(email=ana.email).exists()
    assert not Post.objects.filter(pk__in=[post.pk, question.pk]).exists()
    assert not Comment.objects.filter(author_id=ana.pk).exists()
    assert not Answer.objects.filter(pk=answer.pk).exists()
    assert not PostReaction.objects.exists()
    assert not AnswerVote.objects.exists()
    assert not UserFollow.objects.exists()
    assert not CourseFollow.objects.exists()
    assert not ProfessorRequest.objects.exists()
    assert Report.objects.get().reporter is None  # report kept, reporter dropped
    assert all(not default_storage.exists(f) for f in files)
    assert Post.objects.filter(pk=others_post.pk).exists()  # other people's content stays
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_endorsements_by_a_deleted_professor_are_cleared(ana: User, uni: University) -> None:
    from tests.factories import professor

    prof = professor(university=uni)
    q = PostFactory.create(author=ana, kind=Post.Kind.QUESTION, title="?")
    answer = Answer.objects.create(
        question=q, author=ana, body="a", is_endorsed=True, endorsed_by=prof
    )

    prof.delete()

    answer.refresh_from_db()
    assert answer.endorsed_by is None


@pytest.mark.django_db
def test_password_guesses_are_rate_limited(client: Client, ana: User) -> None:
    client.force_login(ana)
    statuses = [delete(client, "wrong") for _ in range(6)]

    assert statuses[-1] == 429
