import pytest
from django.db import IntegrityError
from django.test import Client
from django.urls import reverse

from accounts.models import User
from moderation import services
from moderation.models import Report
from posts.models import Answer, Comment, Post
from tests.factories import PostFactory, UniversityFactory, UserFactory
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def author(uni: University) -> User:
    return UserFactory.create(university=uni, display_name="Autori")


@pytest.fixture
def reporter(uni: University) -> User:
    return UserFactory.create(university=uni, display_name="Raportuesi")


@pytest.fixture
def admin() -> User:
    return UserFactory.create(role=User.Role.ADMIN, university=None)


@pytest.fixture
def post(author: User) -> Post:
    return PostFactory.create(author=author, body="përmbajtje e keqe")


def report(client: Client, kind: str, pk: int, reason: str = "SPAM") -> int:
    return client.post(reverse("report", args=[kind, pk]), {"reason": reason}).status_code


@pytest.mark.django_db
def test_report_a_post(client: Client, post: Post, reporter: User) -> None:
    client.force_login(reporter)

    assert report(client, "post", post.pk) == 302

    rep = Report.objects.get()
    assert rep.post == post
    assert rep.reporter == reporter
    assert rep.status == Report.Status.OPEN


@pytest.mark.django_db
def test_report_comment_and_answer(
    client: Client, post: Post, author: User, reporter: User
) -> None:
    comment = Comment.objects.create(post=post, author=author, body="c")
    question = PostFactory.create(author=author, kind=Post.Kind.QUESTION, title="?")
    answer = Answer.objects.create(question=question, author=author, body="a")
    client.force_login(reporter)

    report(client, "comment", comment.pk)
    report(client, "answer", answer.pk)

    assert Report.objects.filter(comment=comment).exists()
    assert Report.objects.filter(answer=answer).exists()


@pytest.mark.django_db
def test_one_open_report_per_person(client: Client, post: Post, reporter: User) -> None:
    client.force_login(reporter)

    report(client, "post", post.pk)
    report(client, "post", post.pk, "HARASSMENT")

    assert Report.objects.count() == 1


@pytest.mark.django_db
def test_cannot_report_what_you_cannot_see(client: Client, post: Post) -> None:
    client.force_login(UserFactory.create(university=UniversityFactory.create()))

    assert report(client, "post", post.pk) == 404
    assert not Report.objects.exists()


@pytest.mark.django_db
def test_cannot_report_own_content(client: Client, post: Post, author: User) -> None:
    client.force_login(author)

    assert report(client, "post", post.pk) == 404


@pytest.mark.django_db
def test_unknown_kind_is_404(client: Client, reporter: User) -> None:
    client.force_login(reporter)

    assert report(client, "user", reporter.pk) == 404


def test_database_requires_exactly_one_target(db: None) -> None:
    with pytest.raises(IntegrityError):
        Report.objects.create(reporter=UserFactory.create(), reason="SPAM")


@pytest.mark.django_db
@pytest.mark.parametrize("who", ["student", "professor"])
def test_queue_is_admin_only(client: Client, reporter: User, who: str) -> None:
    from tests.factories import professor

    client.force_login(reporter if who == "student" else professor())

    assert client.get(reverse("moderation_queue")).status_code == 404


@pytest.mark.django_db
def test_student_cannot_act_on_reports(client: Client, post: Post, reporter: User) -> None:
    rep = Report.objects.create(reporter=reporter, post=post, reason="SPAM")
    client.force_login(reporter)

    response = client.post(reverse("moderation_act", args=[rep.pk]), {"action": "hide"})

    assert response.status_code == 404
    post.refresh_from_db()
    assert not post.is_hidden


@pytest.mark.django_db
def test_queue_shows_reports_including_anonymous_authors(
    client: Client, author: User, reporter: User, admin: User
) -> None:
    question = PostFactory.create(
        author=author, kind=Post.Kind.QUESTION, title="Pyetje anonime", is_anonymous=True
    )
    Report.objects.create(reporter=reporter, post=question, reason="HARASSMENT")
    client.force_login(admin)

    html = client.get(reverse("moderation_queue")).content.decode()

    assert "Pyetje anonime" in html
    assert "Autori" in html  # admins may see who wrote it


@pytest.mark.django_db
def test_hide_closes_all_reports_on_that_content(
    client: Client, post: Post, reporter: User, admin: User, uni: University
) -> None:
    r1 = Report.objects.create(reporter=reporter, post=post, reason="SPAM")
    Report.objects.create(reporter=UserFactory.create(university=uni), post=post, reason="OTHER")
    client.force_login(admin)

    client.post(reverse("moderation_act", args=[r1.pk]), {"action": "hide"})

    post.refresh_from_db()
    assert post.is_hidden
    assert not Report.objects.filter(status=Report.Status.OPEN).exists()
    assert Report.objects.get(pk=r1.pk).handled_by == admin
    client.force_login(reporter)
    assert client.get(reverse("post_detail", args=[post.pk])).status_code == 404


@pytest.mark.django_db
def test_suspend_blocks_the_author_and_hides_their_content(
    client: Client, post: Post, author: User, reporter: User, admin: User
) -> None:
    other = PostFactory.create(author=author, body="tjetër")
    rep = Report.objects.create(reporter=reporter, post=post, reason="HARASSMENT")
    author_client = Client()
    author_client.force_login(author)
    client.force_login(admin)

    client.post(reverse("moderation_act", args=[rep.pk]), {"action": "suspend"})

    author.refresh_from_db()
    assert not author.is_active
    assert Report.objects.get().status == Report.Status.SUSPENDED
    # Their existing session no longer works, and their other posts are gone too.
    assert author_client.get(reverse("post_create")).status_code == 302
    client.force_login(reporter)
    assert client.get(reverse("post_detail", args=[other.pk])).status_code == 404
    login = Client().post(
        reverse("account_login"), {"login": author.email, "password": "correct-horse-battery"}
    )
    assert "_auth_user_id" not in login.client.session


@pytest.mark.django_db
def test_admins_cannot_be_suspended_from_the_queue(post: Post, reporter: User, admin: User) -> None:
    admin_post = PostFactory.create(
        author=UserFactory.create(role=User.Role.ADMIN, university=post.university)
    )
    rep = Report.objects.create(reporter=reporter, post=admin_post, reason="SPAM")

    with pytest.raises(PermissionError):
        services.suspend_author(rep, admin)


@pytest.mark.django_db
def test_dismiss_leaves_content_visible(
    client: Client, post: Post, reporter: User, admin: User
) -> None:
    rep = Report.objects.create(reporter=reporter, post=post, reason="OTHER")
    client.force_login(admin)

    client.post(reverse("moderation_act", args=[rep.pk]), {"action": "dismiss"})

    post.refresh_from_db()
    assert not post.is_hidden
    assert Report.objects.get().status == Report.Status.DISMISSED


@pytest.mark.django_db
def test_after_dismissal_the_same_person_can_report_again(
    client: Client, post: Post, reporter: User, admin: User
) -> None:
    services.dismiss(Report.objects.create(reporter=reporter, post=post, reason="OTHER"), admin)
    client.force_login(reporter)

    report(client, "post", post.pk)

    assert Report.objects.filter(status=Report.Status.OPEN).count() == 1


@pytest.mark.django_db
def test_reporter_deleting_account_keeps_the_report(post: Post, reporter: User) -> None:
    Report.objects.create(reporter=reporter, post=post, reason="SPAM")

    reporter.delete()

    assert Report.objects.get().reporter is None


@pytest.mark.django_db
def test_report_link_not_shown_on_own_post(client: Client, post: Post, author: User) -> None:
    client.force_login(author)

    html = client.get(reverse("post_detail", args=[post.pk])).content.decode()

    assert reverse("report", args=["post", post.pk]) not in html
