import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from accounts.models import ProfessorProfile, StudentProfile, User
from tests.factories import UserFactory, professor, unverified_professor


@pytest.mark.django_db
def test_email_is_stored_lowercase() -> None:
    user = User.objects.create_user("Ana.Hoxha@UNITIR.edu.al", "pw", display_name="Ana")

    assert user.email == "ana.hoxha@unitir.edu.al"


@pytest.mark.django_db
def test_emails_are_unique_regardless_of_case() -> None:
    User.objects.create_user("ana@unitir.edu.al", "pw", display_name="Ana")

    with pytest.raises(IntegrityError):
        User.objects.create_user("ANA@unitir.edu.al", "pw", display_name="Ana")


@pytest.mark.django_db
def test_new_users_are_plain_students() -> None:
    user = UserFactory.create()

    assert user.role == User.Role.STUDENT
    assert hasattr(user, "student_profile")
    assert not hasattr(user, "professor_profile")
    assert not user.is_staff
    assert not user.is_superuser
    assert not user.is_verified_professor


@pytest.mark.django_db
def test_superuser_is_an_admin() -> None:
    admin = User.objects.create_superuser("root@unitir.edu.al", "pw", display_name="Root")

    assert admin.is_staff
    assert admin.is_superuser
    assert admin.role == User.Role.ADMIN


def _check_deferred_constraints_now() -> None:
    # The profile/role foreign keys are DEFERRABLE (checked at commit); tests never
    # commit, so ask Postgres to check them immediately.
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


@pytest.mark.django_db
def test_database_rejects_a_student_with_a_professor_profile() -> None:
    user = UserFactory.create()  # a student, with a StudentProfile
    _check_deferred_constraints_now()

    with pytest.raises(IntegrityError), transaction.atomic():
        ProfessorProfile.objects.create(user=user, verified_at=timezone.now())


@pytest.mark.django_db
def test_database_rejects_a_professor_with_a_student_profile() -> None:
    prof = professor()
    _check_deferred_constraints_now()

    with pytest.raises(IntegrityError), transaction.atomic():
        StudentProfile.objects.create(user=prof)


@pytest.mark.django_db
def test_database_rejects_changing_the_role_under_a_profile() -> None:
    user = UserFactory.create()
    _check_deferred_constraints_now()

    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=user.pk).update(role=User.Role.PROFESSOR)


@pytest.mark.django_db
def test_database_rejects_an_unknown_role() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        UserFactory.create(role="SUPERSTAR")


@pytest.mark.django_db
def test_database_rejects_revoked_without_verified() -> None:
    user = unverified_professor()
    _check_deferred_constraints_now()

    with pytest.raises(IntegrityError), transaction.atomic():
        ProfessorProfile.objects.filter(user=user).update(revoked_at=timezone.now())


@pytest.mark.django_db
def test_verified_professor() -> None:
    assert professor().is_verified_professor


@pytest.mark.django_db
@pytest.mark.parametrize("state", ["student", "unverified", "revoked", "admin"])
def test_not_a_verified_professor(state: str) -> None:
    if state == "student":
        user = UserFactory.create()
    elif state == "unverified":
        user = unverified_professor()
    elif state == "revoked":
        user = professor()
        ProfessorProfile.objects.filter(user=user).update(revoked_at=timezone.now())
        user = User.objects.select_related("professor_profile").get(pk=user.pk)
    else:
        user = User.objects.create_superuser("root@x.edu.al", "pw", display_name="R")

    assert not user.is_verified_professor
    assert not user.teaches(1)


@pytest.mark.django_db
def test_natural_key_lookup_ignores_case() -> None:
    user = UserFactory.create(email="ana@unitir.edu.al")

    assert User.objects.get_by_natural_key("ANA@UniTir.edu.al") == user
