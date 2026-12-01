import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from posts.models import Answer, Post
from tests.factories import CourseFactory, PostFactory, UniversityFactory, UserFactory, professor
from universities.models import Course, University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def course(uni: University) -> Course:
    return CourseFactory.create(university=uni)


@pytest.fixture
def answer(uni: University, course: Course) -> Answer:
    question = PostFactory.create(
        author=UserFactory.create(university=uni),
        course=course,
        kind=Post.Kind.QUESTION,
        title="?",
    )
    return Answer.objects.create(
        question=question, author=UserFactory.create(university=uni), body="përgjigje e mirë"
    )


@pytest.fixture
def prof(uni: University, course: Course) -> User:
    p = professor(university=uni, display_name="Prof. Leka")
    course.professors.add(p)
    return p


def endorse(client: Client, answer: Answer, value: str = "1") -> int:
    return client.post(reverse("answer_endorse", args=[answer.pk]), {"endorse": value}).status_code


@pytest.mark.django_db
def test_professor_of_the_course_can_endorse_and_undo(
    client: Client, answer: Answer, prof: User
) -> None:
    client.force_login(prof)

    endorse(client, answer)
    answer.refresh_from_db()
    assert answer.is_endorsed
    assert answer.endorsed_by == prof

    endorse(client, answer, "0")
    answer.refresh_from_db()
    assert not answer.is_endorsed
    assert answer.endorsed_by is None


@pytest.mark.django_db
def test_endorsed_badge_and_button(
    client: Client, answer: Answer, prof: User, uni: University
) -> None:
    client.force_login(prof)
    page = client.get(reverse("post_detail", args=[answer.question_id])).content.decode()
    assert reverse("answer_endorse", args=[answer.pk]) in page

    endorse(client, answer)
    client.force_login(UserFactory.create(university=uni))
    page = client.get(reverse("post_detail", args=[answer.question_id])).content.decode()

    assert "Miratuar nga pedagogu" in page
    assert reverse("answer_endorse", args=[answer.pk]) not in page  # students get no button


@pytest.mark.django_db
def test_student_cannot_endorse(client: Client, answer: Answer, uni: University) -> None:
    client.force_login(UserFactory.create(university=uni))

    assert endorse(client, answer) == 404
    answer.refresh_from_db()
    assert not answer.is_endorsed


@pytest.mark.django_db
def test_professor_of_another_course_cannot_endorse(
    client: Client, answer: Answer, uni: University
) -> None:
    other = professor(university=uni)
    CourseFactory.create(university=uni).professors.add(other)
    client.force_login(other)

    assert endorse(client, answer) == 404


@pytest.mark.django_db
def test_pending_professor_cannot_endorse(
    client: Client, answer: Answer, course: Course, uni: University
) -> None:
    pending = UserFactory.create(
        university=uni, role=User.Role.PROFESSOR, professor_status=User.ProfessorStatus.PENDING
    )
    Course.professors.through.objects.create(course=course, user=pending)
    client.force_login(pending)

    assert endorse(client, answer) == 404


@pytest.mark.django_db
def test_admin_who_does_not_teach_cannot_endorse(client: Client, answer: Answer) -> None:
    client.force_login(UserFactory.create(role=User.Role.ADMIN))

    assert endorse(client, answer) == 404


@pytest.mark.django_db
def test_question_without_a_course_cannot_be_endorsed(
    client: Client, prof: User, uni: University
) -> None:
    question = PostFactory.create(
        author=UserFactory.create(university=uni), kind=Post.Kind.QUESTION, title="?"
    )
    answer = Answer.objects.create(
        question=question, author=UserFactory.create(university=uni), body="x"
    )
    client.force_login(prof)

    assert endorse(client, answer) == 404


@pytest.mark.django_db
def test_endorsed_answers_rank_above_higher_scored_ones(
    client: Client, answer: Answer, prof: User, uni: University
) -> None:
    from posts.models import AnswerVote

    popular = Answer.objects.create(
        question=answer.question, author=UserFactory.create(university=uni), body="popullore"
    )
    AnswerVote.objects.create(user=UserFactory.create(university=uni), answer=popular, value=1)
    client.force_login(prof)
    endorse(client, answer)

    page = client.get(reverse("post_detail", args=[answer.question_id])).content.decode()

    assert page.index("përgjigje e mirë") < page.index("popullore")
