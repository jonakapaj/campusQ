"""The professor verification flow: the only code (besides the Django admin) that
changes a user's role or professor verification."""

from collections.abc import Iterable

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from accounts.models import ProfessorProfile, ProfessorRequest, StudentProfile, User
from universities.models import Course


def latest_request(user: User) -> ProfessorRequest | None:
    return ProfessorRequest.objects.filter(user=user).order_by("-created_at").first()


def can_request(user: User) -> bool:
    """Students without a pending request. (Professors and admins never.)"""
    return (
        user.role == User.Role.STUDENT
        and not ProfessorRequest.objects.filter(
            user=user, status=ProfessorRequest.Status.PENDING
        ).exists()
    )


def submit_request(user: User, *, title: str, message: str) -> ProfessorRequest:
    return ProfessorRequest.objects.create(user=user, title=title, message=message)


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
    student = StudentProfile.objects.filter(user=user).first()
    # The database allows one profile, matching the role: swap them in one transaction.
    StudentProfile.objects.filter(user=user).delete()
    user.role = User.Role.PROFESSOR
    user.save(update_fields=["role"])
    profile, _created = ProfessorProfile.objects.update_or_create(
        user=user,
        defaults={
            "verified_at": timezone.now(),
            "verified_by": admin,
            "revoked_at": None,
            "revoked_by": None,
        },
    )
    if profile.faculty_id is None and student is not None:
        profile.faculty_id = student.faculty_id
        profile.save(update_fields=["faculty"])
    profile.courses_taught.add(
        *[c for c in courses if c.university_id == user.university_id]  # own university only
    )
    _close(request, admin, ProfessorRequest.Status.APPROVED, note="")
    transaction.on_commit(lambda: _email(user, approved=True, note=""))


@transaction.atomic
def reject(request: ProfessorRequest, *, admin: User, note: str = "") -> None:
    request = _lock_pending(request)
    _close(request, admin, ProfessorRequest.Status.REJECTED, note=note)
    user = request.user
    transaction.on_commit(lambda: _email(user, approved=False, note=note))


def revoke(profile: ProfessorProfile, *, admin: User) -> None:
    """Removes the badge and endorsement rights; the record stays for the audit trail."""
    ProfessorProfile.objects.filter(pk=profile.pk, revoked_at__isnull=True).update(
        revoked_at=timezone.now(), revoked_by=admin
    )


def restore(profile: ProfessorProfile, *, admin: User) -> None:
    ProfessorProfile.objects.filter(pk=profile.pk).update(
        revoked_at=None, revoked_by=None, verified_at=timezone.now(), verified_by=admin
    )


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
