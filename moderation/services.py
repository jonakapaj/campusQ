"""Moderation actions. Each one closes every open report on the same content."""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from moderation.models import Report
from posts.models import Answer, Comment, Post


def _same_target(report: Report) -> Q:
    if report.post_id:
        return Q(post_id=report.post_id)
    if report.comment_id:
        return Q(comment_id=report.comment_id)
    return Q(answer_id=report.answer_id)


def _close(report: Report, admin: User, status: str) -> None:
    Report.objects.filter(_same_target(report), status=Report.Status.OPEN).update(
        status=status, handled_by=admin, handled_at=timezone.now()
    )


def _hide(target: Post | Comment | Answer) -> None:
    type(target).objects.filter(pk=target.pk).update(is_hidden=True)


@transaction.atomic
def hide(report: Report, admin: User) -> None:
    _hide(report.target)
    _close(report, admin, Report.Status.HIDDEN)


@transaction.atomic
def suspend_author(report: Report, admin: User) -> None:
    target = report.target
    author = target.author
    if author.is_platform_admin:
        raise PermissionError("Admins can't be suspended from the moderation queue")
    # Inactive users can't sign in, their sessions stop working on the next request,
    # and visible_to() hides everything they wrote.
    User.objects.filter(pk=author.pk).update(is_active=False)
    _hide(target)
    _close(report, admin, Report.Status.SUSPENDED)


@transaction.atomic
def dismiss(report: Report, admin: User) -> None:
    _close(report, admin, Report.Status.DISMISSED)
