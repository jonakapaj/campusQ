from typing import ClassVar

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from posts.models import Answer, Comment, Post


class Report(models.Model):
    class Reason(models.TextChoices):
        SPAM = "SPAM", _("Spam or advertising")
        HARASSMENT = "HARASSMENT", _("Harassment or bullying")
        INAPPROPRIATE = "INAPPROPRIATE", _("Inappropriate or offensive")
        PRIVACY = "PRIVACY", _("Shares someone's private information")
        CHEATING = "CHEATING", _("Cheating (e.g. exam answers during an exam)")
        OTHER = "OTHER", _("Something else")

    class Status(models.TextChoices):
        OPEN = "OPEN", pgettext_lazy("report status", "Open")
        HIDDEN = "HIDDEN", _("Content hidden")
        SUSPENDED = "SUSPENDED", _("Author suspended")
        DISMISSED = "DISMISSED", _("Dismissed")

    # The reporter is kept for admins only and dropped if they delete their account.
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="reports"
    )
    post = models.ForeignKey(
        Post, on_delete=models.CASCADE, null=True, blank=True, related_name="reports"
    )
    comment = models.ForeignKey(
        Comment, on_delete=models.CASCADE, null=True, blank=True, related_name="reports"
    )
    answer = models.ForeignKey(
        Answer, on_delete=models.CASCADE, null=True, blank=True, related_name="reports"
    )
    reason = models.CharField(_("reason"), max_length=20, choices=Reason.choices)
    details = models.TextField(_("details (optional)"), max_length=1000, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)
        verbose_name = _("report")
        verbose_name_plural = _("reports")
        constraints: ClassVar = [
            models.CheckConstraint(
                condition=(
                    Q(post__isnull=False, comment__isnull=True, answer__isnull=True)
                    | Q(post__isnull=True, comment__isnull=False, answer__isnull=True)
                    | Q(post__isnull=True, comment__isnull=True, answer__isnull=False)
                ),
                name="report_has_exactly_one_target",
            ),
            *(
                models.UniqueConstraint(
                    fields=("reporter", field),
                    condition=Q(status="OPEN"),
                    name=f"one_open_report_per_{field}",
                )
                for field in ("post", "comment", "answer")
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_reason_display()} ({self.status})"

    @property
    def target(self) -> Post | Comment | Answer:
        target = self.post or self.comment or self.answer
        assert target is not None  # noqa: S101 (guaranteed by the check constraint)
        return target

    @property
    def target_post(self) -> Post:
        """The post or question to link to."""
        if self.post is not None:
            return self.post
        if self.comment is not None:
            return self.comment.post
        assert self.answer is not None  # noqa: S101
        return self.answer.question
