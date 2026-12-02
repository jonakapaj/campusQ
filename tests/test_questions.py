import pytest
from django.db import IntegrityError
from django.test import Client
from django.urls import reverse

from accounts.models import User
from core.images import process_image
from posts.models import Answer, Post
from social.models import CourseFollow, UserFollow
from tests.factories import (
    CourseFactory,
    PostFactory,
    UniversityFactory,
    UserFactory,
    professor,
    teach,
    unverified_professor,
)
from tests.images import png
from universities.models import Course, University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def course(uni: University) -> Course:
    return CourseFactory.create(university=uni, name="Analizë Matematike")


@pytest.fixture
def asker(uni: University) -> User:
    user = UserFactory.create(university=uni, display_name="Drita Sekrete")
    user.avatar = process_image(png(), square=256)
    user.save()
    return user


@pytest.fixture
def classmate(uni: University) -> User:
    return UserFactory.create(university=uni, display_name="Ben")


@pytest.fixture
def anon_question(asker: User, course: Course) -> Post:
    return PostFactory.create(
        author=asker,
        course=course,
        kind=Post.Kind.QUESTION,
        title="Si zgjidhet ky limit?",
        is_anonymous=True,
    )


def ask(client: Client, **data: str) -> Post:
    client.post(reverse("question_create"), {"title": "Pyetje?", "body": "Detaje", **data})
    return Post.objects.get()


@pytest.mark.django_db
def test_ask_a_question(client: Client, asker: User, course: Course) -> None:
    client.force_login(asker)

    question = ask(client, course=str(course.pk), title="  Si   zgjidhet? ")

    assert question.kind == Post.Kind.QUESTION
    assert question.title == "Si zgjidhet?"
    assert question.course == course
    assert not question.is_anonymous


@pytest.mark.django_db
def test_question_needs_a_title(client: Client, asker: User) -> None:
    client.force_login(asker)

    client.post(reverse("question_create"), {"title": " ", "body": "x"})

    assert not Post.objects.exists()


@pytest.mark.django_db
def test_ask_anonymously(client: Client, asker: User) -> None:
    client.force_login(asker)

    question = ask(client, is_anonymous="on")

    assert question.is_anonymous
    assert question.author == asker  # stored, just never shown to students


def _pages_a_student_can_reach(client: Client, question: Post) -> list[str]:
    urls = [
        reverse("post_detail", args=[question.pk]),
        reverse("home") + "?tab=university",
        reverse("home") + "?tab=following",
        reverse("question_list"),
        reverse("course_detail", args=[question.course_id]),
    ]
    return [client.get(u).content.decode() for u in urls]


@pytest.mark.django_db
def test_anonymous_author_never_appears_for_students(
    client: Client, anon_question: Post, asker: User, classmate: User, course: Course
) -> None:
    # Following both the asker and the course must not reveal anything either.
    UserFollow.objects.create(follower=classmate, followed=asker)
    CourseFollow.objects.create(user=classmate, course=course)
    client.force_login(classmate)

    pages = _pages_a_student_can_reach(client, anon_question)

    assert any("Si zgjidhet ky limit?" in html for html in pages)  # the question is shown
    for html in pages:
        assert "Drita Sekrete" not in html
        # The initials avatar. Matched as element text: a bare "DS" also shows up by
        # chance inside random CSRF tokens.
        assert ">DS<" not in html
        assert reverse("profile", args=[asker.pk]) not in html
        assert asker.avatar.url not in html
    assert "Student anonim" in pages[0]


@pytest.mark.django_db
def test_following_the_asker_does_not_surface_their_anonymous_question(
    client: Client, anon_question: Post, asker: User, classmate: User
) -> None:
    UserFollow.objects.create(follower=classmate, followed=asker)  # but not the course
    client.force_login(classmate)

    html = client.get(reverse("home"), {"tab": "following"}).content.decode()

    assert "Si zgjidhet ky limit?" not in html


@pytest.mark.django_db
def test_the_asker_sees_their_own_name_and_a_note(
    client: Client, anon_question: Post, asker: User
) -> None:
    client.force_login(asker)

    html = client.get(reverse("post_detail", args=[anon_question.pk])).content.decode()

    assert "Drita Sekrete" in html
    assert "Anonim për studentët e tjerë" in html


@pytest.mark.django_db
def test_professor_of_the_course_sees_the_author(
    client: Client, anon_question: Post, course: Course, uni: University
) -> None:
    prof = professor(university=uni)
    teach(prof, course)
    client.force_login(prof)

    html = client.get(reverse("post_detail", args=[anon_question.pk])).content.decode()

    assert "Drita Sekrete" in html


@pytest.mark.django_db
def test_professor_of_another_course_does_not_see_the_author(
    client: Client, anon_question: Post, uni: University
) -> None:
    prof = professor(university=uni)
    teach(prof, CourseFactory.create(university=uni))
    client.force_login(prof)

    html = client.get(reverse("post_detail", args=[anon_question.pk])).content.decode()

    assert "Drita Sekrete" not in html


@pytest.mark.django_db
def test_unverified_professor_does_not_see_the_author(
    client: Client, anon_question: Post, course: Course, uni: University
) -> None:
    pending = unverified_professor(university=uni)
    teach(pending, course)  # even if someone wrongly attached them to the course
    client.force_login(pending)

    html = client.get(reverse("post_detail", args=[anon_question.pk])).content.decode()

    assert "Drita Sekrete" not in html


@pytest.mark.django_db
def test_admin_sees_the_author(client: Client, anon_question: Post) -> None:
    client.force_login(UserFactory.create(role=User.Role.ADMIN))

    html = client.get(reverse("post_detail", args=[anon_question.pk])).content.decode()

    assert "Drita Sekrete" in html


def test_plain_posts_cannot_be_anonymous_even_via_the_form(db: None, client: Client) -> None:
    uni = UniversityFactory.create()
    client.force_login(UserFactory.create(university=uni))

    client.post(reverse("post_create"), {"body": "x", "is_anonymous": "on"})

    assert not Post.objects.get().is_anonymous


@pytest.mark.django_db
def test_answer_a_question(client: Client, anon_question: Post, classmate: User) -> None:
    client.force_login(classmate)

    client.post(reverse("answer_create", args=[anon_question.pk]), {"body": "Përdor `L'Hôpital`"})

    answer = Answer.objects.get()
    assert answer.author == classmate
    assert (
        "<code>L'Hôpital</code>" in answer.body_html
        or "<code>L&#39;Hôpital</code>" in answer.body_html
    )


@pytest.mark.django_db
def test_posts_do_not_take_answers(client: Client, classmate: User, uni: University) -> None:
    post = PostFactory.create(author=UserFactory.create(university=uni))
    client.force_login(classmate)

    assert client.post(reverse("answer_create", args=[post.pk]), {"body": "x"}).status_code == 404


@pytest.mark.django_db
def test_other_university_cannot_answer(client: Client, anon_question: Post) -> None:
    client.force_login(UserFactory.create(university=UniversityFactory.create()))

    response = client.post(reverse("answer_create", args=[anon_question.pk]), {"body": "x"})

    assert response.status_code == 404
    assert not Answer.objects.exists()


@pytest.fixture
def two_answers(anon_question: Post, classmate: User, uni: University) -> tuple[Answer, Answer]:
    a1 = Answer.objects.create(question=anon_question, author=classmate, body="e para")
    a2 = Answer.objects.create(
        question=anon_question, author=UserFactory.create(university=uni), body="e dyta"
    )
    return a1, a2


@pytest.mark.django_db
def test_only_the_asker_can_accept(
    client: Client, two_answers: tuple[Answer, Answer], classmate: User
) -> None:
    a1, _ = two_answers
    client.force_login(classmate)  # the answer's author, not the asker

    assert client.post(reverse("answer_accept", args=[a1.pk]), {"accept": "1"}).status_code == 404
    a1.refresh_from_db()
    assert not a1.is_accepted


@pytest.mark.django_db
def test_accepting_another_answer_moves_the_check(
    client: Client, two_answers: tuple[Answer, Answer], asker: User
) -> None:
    a1, a2 = two_answers
    client.force_login(asker)

    client.post(reverse("answer_accept", args=[a1.pk]), {"accept": "1"})
    client.post(reverse("answer_accept", args=[a2.pk]), {"accept": "1"})

    a1.refresh_from_db()
    a2.refresh_from_db()
    assert not a1.is_accepted
    assert a2.is_accepted

    client.post(reverse("answer_accept", args=[a2.pk]), {"accept": "0"})
    a2.refresh_from_db()
    assert not a2.is_accepted


def test_database_allows_one_accepted_answer(db: None) -> None:
    question = PostFactory.create(kind=Post.Kind.QUESTION, title="?")
    Answer.objects.create(
        question=question, author=UserFactory.create(), body="a", is_accepted=True
    )

    with pytest.raises(IntegrityError):
        Answer.objects.create(
            question=question, author=UserFactory.create(), body="b", is_accepted=True
        )


@pytest.mark.django_db
def test_accepted_answer_is_listed_first_and_question_is_solved(
    client: Client, two_answers: tuple[Answer, Answer], asker: User, classmate: User
) -> None:
    _, a2 = two_answers
    client.force_login(asker)
    client.post(reverse("answer_accept", args=[a2.pk]), {"accept": "1"})
    client.force_login(classmate)

    detail = client.get(reverse("post_detail", args=[a2.question_id])).content.decode()
    listing = client.get(reverse("question_list")).content.decode()

    assert detail.index("e dyta") < detail.index("e para")
    assert "Zgjidhur" in listing


@pytest.mark.django_db
def test_question_filters(
    client: Client,
    two_answers: tuple[Answer, Answer],
    asker: User,
    uni: University,
    classmate: User,
) -> None:
    PostFactory.create(author=asker, kind=Post.Kind.QUESTION, title="Pa përgjigje?")
    client.force_login(classmate)

    unanswered = client.get(reverse("question_list"), {"show": "unanswered"}).content.decode()
    unsolved = client.get(reverse("question_list"), {"show": "unsolved"}).content.decode()

    assert "Pa përgjigje?" in unanswered
    assert "Si zgjidhet ky limit?" not in unanswered
    assert "Si zgjidhet ky limit?" in unsolved


@pytest.mark.django_db
def test_hidden_answers_are_not_shown(
    client: Client, anon_question: Post, classmate: User, uni: University
) -> None:
    Answer.objects.create(question=anon_question, author=classmate, body="fshehur", is_hidden=True)
    client.force_login(classmate)

    html = client.get(reverse("post_detail", args=[anon_question.pk])).content.decode()

    assert "fshehur" not in html


@pytest.mark.django_db
def test_only_author_or_admin_can_delete_an_answer(
    client: Client, two_answers: tuple[Answer, Answer], asker: User
) -> None:
    a1, _ = two_answers
    client.force_login(asker)  # asked the question, didn't write the answer

    assert client.post(reverse("answer_delete", args=[a1.pk])).status_code == 404
    assert Answer.objects.filter(pk=a1.pk).exists()


@pytest.mark.django_db
def test_anonymous_asker_answering_own_question_stays_anonymous(
    client: Client, anon_question: Post, asker: User, classmate: User
) -> None:
    Answer.objects.create(question=anon_question, author=asker, body="E gjeta vetë!")
    client.force_login(classmate)

    html = client.get(reverse("post_detail", args=[anon_question.pk])).content.decode()

    assert "E gjeta vetë!" in html
    assert "Drita Sekrete" not in html
    assert reverse("profile", args=[asker.pk]) not in html
    assert "Pyetësi (anonim)" in html


@pytest.mark.django_db
def test_hidden_answers_do_not_count_as_answered(
    client: Client, anon_question: Post, classmate: User
) -> None:
    Answer.objects.create(question=anon_question, author=classmate, body="x", is_hidden=True)
    client.force_login(classmate)

    html = client.get(reverse("question_list"), {"show": "unanswered"}).content.decode()

    assert "Si zgjidhet ky limit?" in html


@pytest.mark.django_db
def test_pictures_on_anonymous_questions_do_not_reveal_the_asker(
    client: Client, anon_question: Post, asker: User, classmate: User
) -> None:
    from core.images import post_image_variants
    from posts.models import PostImage

    full, thumb = post_image_variants(png())
    PostImage.objects.create(post=anon_question, image=full, thumbnail=thumb)
    client.force_login(classmate)

    for url in [
        reverse("post_detail", args=[anon_question.pk]),
        reverse("question_list"),
        reverse("home") + "?tab=university",
    ]:
        html = client.get(url).content.decode()
        assert 'alt="Foto 1 nga 1"' in html, url
        assert "Drita" not in html, url
        assert "Sekrete" not in html, url
