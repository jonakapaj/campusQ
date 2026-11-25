import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from notifications.models import Notification
from posts.models import Answer, Post
from tests.factories import (
    CourseFactory,
    PostFactory,
    UniversityFactory,
    UserFactory,
    professor,
    teach,
)
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def ana(uni: University) -> User:
    return UserFactory.create(university=uni, display_name="Ana Asker")


@pytest.fixture
def ben(uni: University) -> User:
    return UserFactory.create(university=uni, display_name="Ben Answerer")


@pytest.mark.django_db
def test_comment_notifies_the_post_author(client: Client, ana: User, ben: User) -> None:
    post = PostFactory.create(author=ana)
    client.force_login(ben)

    client.post(reverse("comment_create", args=[post.pk]), {"body": "Bravo"})

    n = Notification.objects.get()
    assert n.recipient == ana
    assert n.kind == Notification.Kind.COMMENT
    assert n.actor == ben


@pytest.mark.django_db
def test_no_notification_for_your_own_comment(client: Client, ana: User) -> None:
    post = PostFactory.create(author=ana)
    client.force_login(ana)

    client.post(reverse("comment_create", args=[post.pk]), {"body": "Shënim"})

    assert not Notification.objects.exists()


@pytest.mark.django_db
def test_answer_accept_endorse_and_follow_notifications(
    client: Client, ana: User, ben: User, uni: University
) -> None:
    course = CourseFactory.create(university=uni)
    prof = professor(university=uni, display_name="Prof. Leka")
    teach(prof, course)
    question = PostFactory.create(author=ana, kind=Post.Kind.QUESTION, title="?", course=course)

    client.force_login(ben)
    client.post(reverse("answer_create", args=[question.pk]), {"body": "Kështu"})
    answer = Answer.objects.get()
    client.post(reverse("follow_user", args=[ana.pk]), {"follow": "1"})
    client.post(reverse("follow_user", args=[ana.pk]), {"follow": "0"})
    client.post(reverse("follow_user", args=[ana.pk]), {"follow": "1"})  # no second one
    client.force_login(ana)
    client.post(reverse("answer_accept", args=[answer.pk]), {"accept": "1"})
    client.force_login(prof)
    client.post(reverse("answer_endorse", args=[answer.pk]), {"endorse": "1"})
    client.post(reverse("answer_endorse", args=[answer.pk]), {"endorse": "1"})  # already endorsed

    kinds = sorted(Notification.objects.values_list("recipient__display_name", "kind"))
    assert kinds == [
        ("Ana Asker", "ANSWER"),
        ("Ana Asker", "FOLLOW"),
        ("Ben Answerer", "ACCEPTED"),
        ("Ben Answerer", "ENDORSED"),
    ]


@pytest.mark.django_db
def test_anonymous_asker_accepting_does_not_reveal_them(
    client: Client, ana: User, ben: User
) -> None:
    question = PostFactory.create(
        author=ana, kind=Post.Kind.QUESTION, title="Anonime?", is_anonymous=True
    )
    answer = Answer.objects.create(question=question, author=ben, body="x")
    client.force_login(ana)
    client.post(reverse("answer_accept", args=[answer.pk]), {"accept": "1"})

    n = Notification.objects.get(recipient=ben)
    assert n.actor is None
    client.force_login(ben)
    html = client.get(reverse("notification_list")).content.decode()
    assert "Pyetësi e pranoi përgjigjen tënde" in html
    assert "Ana Asker" not in html
    assert reverse("profile", args=[ana.pk]) not in html


@pytest.mark.django_db
def test_list_is_private_and_marks_read(client: Client, ana: User, ben: User) -> None:
    post = PostFactory.create(author=ana, body="Postimi i Anës")
    Notification.objects.create(recipient=ana, kind="COMMENT", actor=ben, post=post)
    client.force_login(ben)
    assert "Postimi i Anës" not in client.get(reverse("notification_list")).content.decode()

    client.force_login(ana)
    home = client.get(reverse("home")).content.decode()
    assert "Njoftimet (1)" in home
    html = client.get(reverse("notification_list")).content.decode()
    assert "Ben Answerer" in html
    assert not Notification.objects.filter(is_read=False).exists()


@pytest.mark.django_db
def test_notifications_about_hidden_posts_disappear(client: Client, ana: User, ben: User) -> None:
    post = PostFactory.create(author=ana, body="do fshihet")
    Notification.objects.create(recipient=ana, kind="COMMENT", actor=ben, post=post)
    Post.objects.filter(pk=post.pk).update(is_hidden=True)
    client.force_login(ana)

    html = client.get(reverse("notification_list")).content.decode()

    assert "do fshihet" not in html


@pytest.mark.django_db
def test_mark_all_read(client: Client, ana: User, ben: User) -> None:
    Notification.objects.create(recipient=ana, kind="FOLLOW", actor=ben)
    client.force_login(ana)

    client.post(reverse("notifications_read"))

    assert not Notification.objects.filter(is_read=False).exists()


@pytest.mark.django_db
def test_deleting_the_post_deletes_its_notifications(ana: User, ben: User) -> None:
    post = PostFactory.create(author=ana)
    Notification.objects.create(recipient=ana, kind="COMMENT", actor=ben, post=post)

    post.delete()

    assert not Notification.objects.exists()


@pytest.mark.django_db
def test_badge_endpoint_counts_unread(client: Client, ana: User, ben: User) -> None:
    client.force_login(ana)
    empty = client.get(reverse("notifications_badge"))
    Notification.objects.create(recipient=ana, kind="FOLLOW", actor=ben)

    response = client.get(reverse("notifications_badge"))

    assert ">1<" not in empty.content.decode()
    assert ">1<" in response.content.decode()
    assert 'hx-trigger="every 30s' in response.content.decode()  # keeps polling
    assert response["Cache-Control"] == "no-store"


@pytest.mark.django_db
def test_badge_requires_login(client: Client) -> None:
    assert client.get(reverse("notifications_badge")).status_code == 302


@pytest.mark.django_db
def test_admins_see_notifications_about_posts(client: Client, ben: User) -> None:
    admin = UserFactory.create(role=User.Role.ADMIN, university=None)
    post = PostFactory.create(author=ben, body="Postim për adminin")
    Notification.objects.create(recipient=admin, kind="COMMENT", actor=ben, post=post)
    Notification.objects.create(recipient=admin, kind="FOLLOW", actor=ben)

    assert Notification.objects.visible_to(admin).count() == 2
