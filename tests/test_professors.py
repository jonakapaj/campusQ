import pytest
from django.core import mail
from django.test import Client
from django.urls import reverse

from accounts import professors
from accounts.models import ProfessorRequest, StudentProfile, User
from tests.factories import CourseFactory, UniversityFactory, UserFactory
from universities.models import University


@pytest.fixture
def uni() -> University:
    return UniversityFactory.create()


@pytest.fixture
def student(uni: University) -> User:
    return UserFactory.create(university=uni, display_name="Prof. Arben Kola")


@pytest.fixture
def admin() -> User:
    return UserFactory.create(role=User.Role.ADMIN, university=None, display_name="Admin")


def request_professor(client: Client) -> None:
    client.post(
        reverse("professor_request"),
        {"title": "Lektor, Departamenti i Informatikës", "message": "Jap Algoritme."},
    )


@pytest.mark.django_db
def test_student_can_request_and_becomes_pending(client: Client, student: User) -> None:
    client.force_login(student)

    request_professor(client)

    student.refresh_from_db()
    request = professors.latest_request(student)
    assert request is not None
    assert request.status == ProfessorRequest.Status.PENDING
    assert student.role == User.Role.STUDENT  # not a professor until approved
    assert not student.is_verified_professor
    assert ProfessorRequest.objects.get().user == student


@pytest.mark.django_db
def test_cannot_send_a_second_request_while_pending(client: Client, student: User) -> None:
    client.force_login(student)

    request_professor(client)
    request_professor(client)

    assert ProfessorRequest.objects.count() == 1


@pytest.mark.django_db
def test_request_form_cannot_set_role_or_status(client: Client, student: User) -> None:
    client.force_login(student)

    client.post(
        reverse("professor_request"),
        {"title": "x", "message": "y", "status": "APPROVED", "role": "PROFESSOR"},
    )

    student.refresh_from_db()
    assert student.role == User.Role.STUDENT
    assert ProfessorRequest.objects.get().status == ProfessorRequest.Status.PENDING


@pytest.mark.django_db
@pytest.mark.parametrize("who", ["student", "professor", "anonymous"])
def test_review_page_is_admin_only(client: Client, student: User, who: str) -> None:
    from tests.factories import professor

    if who == "student":
        client.force_login(student)
    elif who == "professor":
        client.force_login(professor())

    response = client.get(reverse("review_professors"))

    assert response.status_code == (302 if who == "anonymous" else 404)


@pytest.mark.django_db
def test_student_cannot_approve_themselves(client: Client, student: User) -> None:
    client.force_login(student)
    request_professor(client)
    req = ProfessorRequest.objects.get()

    response = client.post(
        reverse("review_decide", args=[req.pk]), {f"r{req.pk}-decision": "approve"}
    )

    assert response.status_code == 404
    student.refresh_from_db()
    assert not student.is_verified_professor


@pytest.mark.django_db
def test_admin_approves_with_courses(
    client: Client,
    student: User,
    admin: User,
    uni: University,
    django_capture_on_commit_callbacks: object,
) -> None:
    course = CourseFactory.create(university=uni)
    req = professors.submit_request(student, title="t", message="m")
    client.force_login(admin)

    page = client.get(reverse("review_professors")).content.decode()
    assert "Prof. Arben Kola" in page
    with django_capture_on_commit_callbacks(execute=True):  # type: ignore[operator]
        client.post(
            reverse("review_decide", args=[req.pk]),
            {f"r{req.pk}-decision": "approve", f"r{req.pk}-courses": [course.pk]},
        )

    student.refresh_from_db()
    req.refresh_from_db()
    assert student.is_verified_professor
    assert req.status == ProfessorRequest.Status.APPROVED
    assert req.reviewed_by == admin
    assert list(student.professor_profile.courses_taught.all()) == [course]
    assert not StudentProfile.objects.filter(user=student).exists()  # swapped
    assert len(mail.outbox) == 1
    assert "Profesor i verifikuar" in mail.outbox[0].subject


@pytest.mark.django_db
def test_admin_rejects_with_a_note(
    client: Client, student: User, admin: User, django_capture_on_commit_callbacks: object
) -> None:
    req = professors.submit_request(student, title="t", message="m")
    client.force_login(admin)

    with django_capture_on_commit_callbacks(execute=True):  # type: ignore[operator]
        client.post(
            reverse("review_decide", args=[req.pk]),
            {f"r{req.pk}-decision": "reject", f"r{req.pk}-note": "Na dërgo një lidhje."},
        )

    student.refresh_from_db()
    assert not student.is_verified_professor
    request = professors.latest_request(student)
    assert request is not None
    assert request.status == ProfessorRequest.Status.REJECTED
    assert student.role == User.Role.STUDENT
    assert "Na dërgo një lidhje." in mail.outbox[0].body


@pytest.mark.django_db
def test_rejected_user_can_request_again(client: Client, student: User, admin: User) -> None:
    professors.reject(professors.submit_request(student, title="t", message="m"), admin=admin)
    client.force_login(student)

    request_professor(client)

    assert ProfessorRequest.objects.filter(status="PENDING").count() == 1


@pytest.mark.django_db
def test_a_decided_request_cannot_be_decided_again(
    client: Client, student: User, admin: User
) -> None:
    req = professors.submit_request(student, title="t", message="m")
    professors.reject(req, admin=admin)
    client.force_login(admin)

    response = client.post(
        reverse("review_decide", args=[req.pk]), {f"r{req.pk}-decision": "approve"}
    )

    assert response.status_code == 404
    student.refresh_from_db()
    assert not student.is_verified_professor


@pytest.mark.django_db
def test_approving_twice_via_service_is_refused(student: User, admin: User) -> None:
    req = professors.submit_request(student, title="t", message="m")
    professors.approve(req, admin=admin)

    with pytest.raises(ProfessorRequest.DoesNotExist):
        professors.approve(req, admin=admin)


@pytest.mark.django_db
def test_badge_shows_on_profile_after_approval(client: Client, student: User, admin: User) -> None:
    professors.approve(professors.submit_request(student, title="t", message="m"), admin=admin)
    client.force_login(UserFactory.create())

    html = client.get(reverse("profile", args=[student.pk])).content.decode()

    assert "Profesor i verifikuar" in html


@pytest.mark.django_db
def test_suspended_admin_loses_review_access(client: Client, admin: User) -> None:
    admin.is_active = False
    admin.save()
    client.force_login(admin)

    assert client.get(reverse("review_professors")).status_code != 200


@pytest.mark.django_db
def test_cannot_assign_another_universitys_course(
    client: Client, student: User, admin: User
) -> None:
    foreign = CourseFactory.create()
    req = professors.submit_request(student, title="t", message="m")
    client.force_login(admin)

    client.post(
        reverse("review_decide", args=[req.pk]),
        {f"r{req.pk}-decision": "approve", f"r{req.pk}-courses": [foreign.pk]},
    )

    student.refresh_from_db()
    assert not student.is_verified_professor  # the form is rejected as a whole
    assert not foreign.professor_profiles.exists()


@pytest.mark.django_db
def test_service_also_refuses_foreign_courses(student: User, admin: User) -> None:
    foreign = CourseFactory.create()

    professors.approve(
        professors.submit_request(student, title="t", message="m"), admin=admin, courses=[foreign]
    )

    assert not foreign.professor_profiles.exists()
