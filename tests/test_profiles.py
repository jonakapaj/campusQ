import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from tests.factories import FacultyFactory, UniversityFactory, UserFactory


@pytest.fixture
def ana() -> User:
    uni = UniversityFactory.create(name="Universiteti i Tiranës")
    return UserFactory.create(
        display_name="Ëngjëll Çela",
        university=uni,
        faculty=FacultyFactory.create(university=uni, name="Fakulteti i Shkencave"),
        study_program="Informatikë",
        year=2,
        bio="Më pëlqen matematika.",
    )


@pytest.mark.django_db
def test_profile_requires_login(client: Client, ana: User) -> None:
    response = client.get(reverse("profile", args=[ana.pk]))

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("account_login"))


@pytest.mark.django_db
def test_unverified_session_cannot_see_profiles(client: Client, ana: User) -> None:
    client.force_login(UserFactory.create(verified=False))

    response = client.get(reverse("profile", args=[ana.pk]))

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("account_email_verification_sent"))


@pytest.mark.django_db
def test_profile_shows_details_with_albanian_characters(client: Client, ana: User) -> None:
    client.force_login(UserFactory.create())

    html = client.get(reverse("profile", args=[ana.pk])).content.decode()

    assert "Ëngjëll Çela" in html
    assert "Universiteti i Tiranës" in html
    assert "Fakulteti i Shkencave" in html
    assert "Informatikë" in html
    assert "Viti 2" in html
    assert "Më pëlqen matematika." in html
    assert "ËÇ" in html  # initials avatar
    assert "Ndrysho profilin" not in html  # not your own profile


@pytest.mark.django_db
def test_students_of_other_universities_can_see_profiles(client: Client, ana: User) -> None:
    client.force_login(UserFactory.create(university=UniversityFactory.create()))

    assert client.get(reverse("profile", args=[ana.pk])).status_code == 200


@pytest.mark.django_db
def test_suspended_users_profile_is_hidden(client: Client, ana: User) -> None:
    ana.is_active = False
    ana.save()
    client.force_login(UserFactory.create())

    assert client.get(reverse("profile", args=[ana.pk])).status_code == 404


@pytest.mark.django_db
def test_profile_page_is_one_query_for_the_person(client: Client, ana: User) -> None:
    client.force_login(UserFactory.create())
    client.get(reverse("profile", args=[ana.pk]))  # warm up session/auth queries

    with CaptureQueriesContext(connection) as ctx:
        client.get(reverse("profile", args=[ana.pk]))

    person_queries = [q for q in ctx.captured_queries if '"universities_faculty"' in q["sql"]]
    assert len(person_queries) == 1  # joined, not fetched lazily


@pytest.mark.django_db
def test_user_can_edit_own_profile(client: Client, ana: User) -> None:
    client.force_login(ana)
    other_faculty = FacultyFactory.create(university=ana.university, name="Fakulteti Juridik")

    response = client.post(
        reverse("profile_edit"),
        {
            "display_name": "  Ëngjëll   Çela ",
            "faculty": other_faculty.pk,
            "study_program": "Drejtësi",
            "year": 3,
            "bio": "Përshëndetje!",
        },
    )

    assert response.status_code == 302
    ana.refresh_from_db()
    assert ana.display_name == "Ëngjëll Çela"
    assert ana.student_profile.faculty == other_faculty
    assert ana.student_profile.study_program == "Drejtësi"
    assert ana.student_profile.year == 3


@pytest.mark.django_db
def test_cannot_pick_a_faculty_of_another_university(client: Client, ana: User) -> None:
    client.force_login(ana)
    foreign = FacultyFactory.create()  # different university

    response = client.post(reverse("profile_edit"), {"display_name": "Ana", "faculty": foreign.pk})

    assert response.status_code == 200  # form re-rendered with an error
    ana.refresh_from_db()
    assert ana.student_profile.faculty != foreign


@pytest.mark.django_db
def test_edit_cannot_change_role_email_university_or_staff(client: Client, ana: User) -> None:
    client.force_login(ana)
    uni = ana.university

    client.post(
        reverse("profile_edit"),
        {
            "display_name": "Ana",
            "role": "ADMIN",
            "professor_status": "VERIFIED",
            "verified_at": "2026-01-01 10:00",
            "academic_title": "PROF_DR",
            "email": "evil@gmail.com",
            "university": UniversityFactory.create().pk,
            "is_staff": "on",
            "is_superuser": "on",
        },
    )

    ana.refresh_from_db()
    assert ana.role == User.Role.STUDENT
    assert not hasattr(ana, "professor_profile")
    assert ana.email.endswith("@unitir.edu.al")
    assert ana.university == uni
    assert not ana.is_staff
    assert not ana.is_superuser
    assert not ana.is_platform_admin


@pytest.mark.django_db
@pytest.mark.parametrize("year", [0, 7, -1])
def test_year_out_of_range_is_rejected(client: Client, ana: User, year: int) -> None:
    client.force_login(ana)

    response = client.post(reverse("profile_edit"), {"display_name": "Ana", "year": year})

    assert response.status_code == 200
    ana.refresh_from_db()
    assert ana.student_profile.year == 2


@pytest.mark.django_db
def test_bio_is_capped_at_500_characters(client: Client, ana: User) -> None:
    client.force_login(ana)

    client.post(reverse("profile_edit"), {"display_name": "Ana", "bio": "x" * 501})

    ana.refresh_from_db()
    assert ana.bio == "Më pëlqen matematika."


@pytest.mark.django_db
def test_bio_is_escaped(client: Client, ana: User) -> None:
    ana.bio = "<script>alert(1)</script>"
    ana.save()
    client.force_login(UserFactory.create())

    html = client.get(reverse("profile", args=[ana.pk])).content.decode()

    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


@pytest.mark.django_db
def test_edit_profile_requires_login(client: Client) -> None:
    response = client.post(reverse("profile_edit"), {"display_name": "X"})

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("account_login"))


@pytest.mark.parametrize(
    ("name", "initials"),
    [("Ëngjëll Çela", "ËÇ"), ("ana", "A"), ("Ana Maria Hoxha", "AM"), ("", "?")],
)
def test_initials(name: str, initials: str) -> None:
    assert User(display_name=name, email="").initials == initials


@pytest.mark.django_db
def test_platform_admin_requires_admin_role_or_superuser() -> None:
    assert not UserFactory.create().is_platform_admin
    assert UserFactory.create(role=User.Role.ADMIN).is_platform_admin
    assert not UserFactory.create(role=User.Role.ADMIN, is_active=False).is_platform_admin
    assert User.objects.create_superuser("r@x.edu.al", "pw", display_name="R").is_platform_admin


# --- Richer profiles -------------------------------------------------------------

from posts.models import Answer, Post  # noqa: E402
from tests.factories import CourseFactory, PostFactory, professor, teach  # noqa: E402


@pytest.mark.django_db
def test_profile_lists_courses_posts_questions_and_answers(client: Client, ana: User) -> None:
    uni = ana.university
    course = CourseFactory.create(university=uni, name="Statistikë")
    ana.student_profile.enrolled_courses.add(course)
    PostFactory.create(author=ana, body="Postimi publik i Anës")
    PostFactory.create(author=ana, kind=Post.Kind.QUESTION, title="Pyetja publike e Anës?")
    q = PostFactory.create(
        author=UserFactory.create(university=uni),
        kind=Post.Kind.QUESTION,
        title="Pyetja e dikujt tjetër?",
    )
    Answer.objects.create(question=q, author=ana, body="Përgjigjja e Anës", is_accepted=True)
    client.force_login(UserFactory.create(university=uni))

    html = client.get(reverse("profile", args=[ana.pk])).content.decode()

    for text in [
        "Statistikë",
        "Postimi publik i Anës",
        "Pyetja publike e Anës?",
        "Pyetja e dikujt tjetër?",
        "E pranuar",
    ]:
        assert text in html, text


@pytest.mark.django_db
def test_profile_never_links_a_person_to_their_anonymous_questions(
    client: Client, ana: User
) -> None:
    uni = ana.university
    secret = PostFactory.create(
        author=ana, kind=Post.Kind.QUESTION, title="Pyetje sekrete?", is_anonymous=True
    )
    Answer.objects.create(question=secret, author=ana, body="Vetë-përgjigje sekrete")
    viewer = UserFactory.create(university=uni)

    for who in (viewer, professor(university=uni)):
        client.force_login(who)
        html = client.get(reverse("profile", args=[ana.pk])).content.decode()
        assert "Pyetje sekrete?" not in html
        assert "Vetë-përgjigje sekrete" not in html
        assert reverse("post_detail", args=[secret.pk]) not in html


@pytest.mark.django_db
def test_other_universities_see_the_profile_but_not_the_activity(client: Client, ana: User) -> None:
    PostFactory.create(author=ana, body="Vetëm për universitetin tim")
    client.force_login(UserFactory.create(university=UniversityFactory.create()))

    html = client.get(reverse("profile", args=[ana.pk])).content.decode()

    assert "Vetëm për universitetin tim" not in html
    assert "i shohin vetëm anëtarët e" in html


@pytest.mark.django_db
def test_professor_profile_shows_courses_taught(client: Client, ana: User) -> None:
    prof = professor(university=ana.university)
    teach(prof, CourseFactory.create(university=ana.university, name="Fizikë Kuantike"))
    client.force_login(ana)

    html = client.get(reverse("profile", args=[prof.pk])).content.decode()

    assert "Lëndët që jep" in html
    assert "Fizikë Kuantike" in html


@pytest.mark.django_db
def test_editing_courses_from_the_profile_returns_to_it(client: Client, ana: User) -> None:
    from django.utils import timezone

    User.objects.filter(pk=ana.pk).update(onboarded_at=timezone.now())
    course = CourseFactory.create(university=ana.university)
    client.force_login(ana)

    response = client.post(reverse("onboarding", args=[2]) + "?again=1", {"picked": [course.pk]})

    assert response["Location"] == reverse("profile", args=[ana.pk])
    assert list(ana.student_profile.enrolled_courses.all()) == [course]
