"""The professor verification flow. Roles only ever change here or in the Django admin."""

from collections.abc import Iterable

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from accounts.models import ProfessorRequest, User
from universities.models import Course


def can_request(user: User) -> bool:
    return user.role == User.Role.STUDENT and user.professor_status in {
        User.ProfessorStatus.NONE,
        User.ProfessorStatus.REJECTED,
    }


@transaction.atomic
def submit_request(user: User, *, title: str, message: str) -> ProfessorRequest:
    request = ProfessorRequest.objects.create(user=user, title=title, message=message)
    user.professor_status = User.ProfessorStatus.PENDING
    user.save(update_fields=["professor_status"])
    return request


def _lock_pending(request: ProfessorRequest) -> ProfessorRequest:
    # Two admins clicking at once: only the first sees it PENDING.
    return (
        ProfessorRequest.objects.select_for_update()
        .select_related("user")
        .get(pk=request.pk, status=ProfessorRequest.Status.PENDING)
    )


@transaction.atomic
def approve(request: ProfessorRequest, *, admin: User, courses: Iterable[Course] = ()) -> None:
    request = _lock_pending(request)
    user = request.user
    user.role = User.Role.PROFESSOR
    user.professor_status = User.ProfessorStatus.VERIFIED
    user.save(update_fields=["role", "professor_status"])
    for course in courses:
        if course.university_id == user.university_id:  # never another university's course
            course.professors.add(user)
    _close(request, admin, ProfessorRequest.Status.APPROVED, note="")
    transaction.on_commit(lambda: _email(user, approved=True, note=""))


@transaction.atomic
def reject(request: ProfessorRequest, *, admin: User, note: str = "") -> None:
    request = _lock_pending(request)
    user = request.user
    user.role = User.Role.STUDENT
    user.professor_status = User.ProfessorStatus.REJECTED
    user.save(update_fields=["role", "professor_status"])
    _close(request, admin, ProfessorRequest.Status.REJECTED, note=note)
    transaction.on_commit(lambda: _email(user, approved=False, note=note))


def _close(request: ProfessorRequest, admin: User, status: str, *, note: str) -> None:
    request.status = status
    request.reviewed_by = admin
    request.reviewed_at = timezone.now()
    request.review_note = note
    request.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note"])


def _email(user: User, *, approved: bool, note: str) -> None:
    with translation.override(settings.LANGUAGE_CODE):
        if approved:
            subject = _("You're now a Verified Professor on CampusQ")
            body = _(
                "An admin verified your professor account. Your answers now carry the "
                "Verified Professor badge, and you can endorse answers in the courses "
                "you teach."
            )
        else:
            subject = _("Your professor request on CampusQ")
            body = _("An admin could not verify your professor account.")
            if note:
                body += "\n\n" + note
        send_mail(f"[CampusQ] {subject}", body, None, [user.email])
