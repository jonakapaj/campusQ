from typing import TYPE_CHECKING, ClassVar

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from posts.models import Answer, Comment, Post, visible_post_q

if TYPE_CHECKING:
    from accounts.models import User


class NotificationQuerySet(models.QuerySet["Notification"]):
    def visible_to(self, user: "User") -> "NotificationQuerySet":
        """The user's own notifications, minus ones about content they can't see any more."""
        return self.filter(recipient=user).filter(
            Q(post__isnull=True) | visible_post_q(user, "post__"),
            Q(actor__isnull=True) | Q(actor__is_active=True),
        )


class Notification(models.Model):
    class Kind(models.TextChoices):
        COMMENT = "COMMENT", _("New comment on your post")
        ANSWER = "ANSWER", _("New answer to your question")
        ACCEPTED = "ACCEPTED", _("Your answer was accepted")
        ENDORSED = "ENDORSED", _("A professor endorsed your answer")
        FOLLOW = "FOLLOW", _("New follower")

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    # Null when the actor must stay anonymous to the recipient.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    post = models.ForeignKey(
        Post, on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    comment = models.ForeignKey(
        Comment, on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    answer = models.ForeignKey(
        Answer, on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = NotificationQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("notification")
        verbose_name_plural = _("notifications")
        indexes: ClassVar = [
            models.Index(fields=("recipient", "-created_at", "-id"), name="notification_list"),
            # The unread badge runs on every page: a small index of unread rows only.
            models.Index(
                fields=("recipient",), condition=Q(is_read=False), name="notification_unread"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} → {self.recipient_id}"
