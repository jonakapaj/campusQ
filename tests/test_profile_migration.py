"""The data migration into Student/ProfessorProfile: forward, and back again."""

from datetime import UTC, datetime

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("accounts", "0004_professor_request"), ("universities", "0003_course")]
AFTER = [("accounts", "0006_move_to_profiles")]
APPROVED_AT = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)


def migrate(targets: list[tuple[str, str]]) -> object:
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor.loader.build_graph()
    return executor.loader.project_state(targets).apps


@pytest.mark.django_db(transaction=True)
def test_profiles_migration_forward_and_back() -> None:
    apps = migrate(BEFORE)
    User = apps.get_model("accounts", "User")  # type: ignore[attr-defined]
    Uni = apps.get_model("universities", "University")  # type: ignore[attr-defined]  # noqa: N806
    Faculty = apps.get_model("universities", "Faculty")  # type: ignore[attr-defined]
    Course = apps.get_model("universities", "Course")  # type: ignore[attr-defined]
    Request = apps.get_model("accounts", "ProfessorRequest")  # type: ignore[attr-defined]  # noqa: N806

    uni = Uni.objects.create(name="UT", status="ACTIVE")
    fac = Faculty.objects.create(university=uni, name="FSHN")
    course = Course.objects.create(university=uni, name="Algoritme")
    admin = User.objects.create(email="admin@x.edu.al", display_name="A", role="ADMIN")
    student = User.objects.create(
        email="s@x.edu.al", display_name="S", university=uni, faculty=fac,
        field_of_study="Informatikë", year=2,
    )  # fmt: skip
    pending = User.objects.create(
        email="p@x.edu.al", display_name="P", university=uni, professor_status="PENDING"
    )
    Request.objects.create(user=pending, title="t", message="m", status="PENDING")
    prof = User.objects.create(
        email="prof@x.edu.al", display_name="Prof", university=uni, faculty=fac,
        role="PROFESSOR", professor_status="VERIFIED",
    )  # fmt: skip
    Request.objects.create(
        user=prof, title="t", message="m", status="APPROVED", reviewed_by=admin,
        reviewed_at=APPROVED_AT,
    )  # fmt: skip
    course.professors.add(prof)

    # Forward ------------------------------------------------------------------
    apps = migrate(AFTER)
    SP = apps.get_model("accounts", "StudentProfile")  # type: ignore[attr-defined]  # noqa: N806
    PP = apps.get_model("accounts", "ProfessorProfile")  # type: ignore[attr-defined]  # noqa: N806

    sp = SP.objects.get(user_id=student.pk)
    assert (sp.faculty_id, sp.study_program, sp.year) == (fac.pk, "Informatikë", 2)
    assert SP.objects.filter(user_id=pending.pk).exists()  # still a student, request kept
    assert not PP.objects.filter(user_id=pending.pk).exists()
    pp = PP.objects.get(user_id=prof.pk)
    assert pp.verified_at == APPROVED_AT
    assert pp.verified_by_id == admin.pk
    assert pp.revoked_at is None
    assert pp.faculty_id == fac.pk
    assert list(pp.courses_taught.values_list("pk", flat=True)) == [course.pk]
    assert not SP.objects.filter(user_id=prof.pk).exists()
    assert not SP.objects.filter(user_id=admin.pk).exists()
    assert not PP.objects.filter(user_id=admin.pk).exists()

    # Back ---------------------------------------------------------------------
    apps = migrate(BEFORE)
    User = apps.get_model("accounts", "User")  # type: ignore[attr-defined]
    Course = apps.get_model("universities", "Course")  # type: ignore[attr-defined]
    s = User.objects.get(pk=student.pk)
    assert (s.faculty_id, s.field_of_study, s.year) == (fac.pk, "Informatikë", 2)
    assert User.objects.get(pk=prof.pk).professor_status == "VERIFIED"
    assert User.objects.get(pk=pending.pk).professor_status == "PENDING"
    assert list(Course.objects.get(pk=course.pk).professors.values_list("pk", flat=True)) == [
        prof.pk
    ]

    # Leave the database fully migrated for the other tests.
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())
