"""Move role-specific data from User into StudentProfile / ProfessorProfile.

Reversible: going back copies everything into the old User columns and
Course.professors. Approved professors keep their status (verified_at/verified_by
come from their approved request when there is one).
"""

from django.db import migrations
from django.utils import timezone


def forward(apps, schema_editor):  # type: ignore[no-untyped-def]
    User = apps.get_model("accounts", "User")
    StudentProfile = apps.get_model("accounts", "StudentProfile")
    ProfessorProfile = apps.get_model("accounts", "ProfessorProfile")
    ProfessorRequest = apps.get_model("accounts", "ProfessorRequest")
    Course = apps.get_model("universities", "Course")

    for user in User.objects.all().iterator():
        if user.role == "PROFESSOR":
            approved = (
                ProfessorRequest.objects.filter(user=user, status="APPROVED")
                .order_by("-reviewed_at")
                .first()
            )
            verified = user.professor_status == "VERIFIED"
            profile = ProfessorProfile.objects.create(
                user=user,
                faculty_id=user.faculty_id,
                verified_at=(approved.reviewed_at if approved and approved.reviewed_at
                             else timezone.now()) if verified else None,
                verified_by_id=approved.reviewed_by_id if approved and verified else None,
            )
            profile.courses_taught.set(Course.objects.filter(professors=user))
        elif user.role == "STUDENT":
            StudentProfile.objects.create(
                user=user,
                faculty_id=user.faculty_id,
                study_program=user.field_of_study,
                year=user.year,
            )
        # ADMIN: no profile.


def backward(apps, schema_editor):  # type: ignore[no-untyped-def]
    User = apps.get_model("accounts", "User")
    StudentProfile = apps.get_model("accounts", "StudentProfile")
    ProfessorProfile = apps.get_model("accounts", "ProfessorProfile")
    ProfessorRequest = apps.get_model("accounts", "ProfessorRequest")

    for sp in StudentProfile.objects.all():
        User.objects.filter(pk=sp.user_id).update(
            faculty_id=sp.faculty_id, field_of_study=sp.study_program, year=sp.year
        )
    for pp in ProfessorProfile.objects.all():
        verified = pp.verified_at is not None and pp.revoked_at is None
        User.objects.filter(pk=pp.user_id).update(
            faculty_id=pp.faculty_id, professor_status="VERIFIED" if verified else "NONE"
        )
        for course in pp.courses_taught.all():
            course.professors.add(pp.user_id)
    # Students with a pending/rejected request get that status back.
    for status in ("PENDING", "REJECTED"):
        users = ProfessorRequest.objects.filter(status=status).values("user_id")
        User.objects.filter(pk__in=users, role="STUDENT").update(professor_status=status)
    StudentProfile.objects.all().delete()
    ProfessorProfile.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0005_profiles"),
        ("universities", "0003_course"),
    ]

    operations = [migrations.RunPython(forward, backward)]
