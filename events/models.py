from typing import TYPE_CHECKING, ClassVar

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from universities.models import University

if TYPE_CHECKING:
    from accounts.models import User


class EventQuerySet(models.QuerySet["Event"]):
    def visible_to(self, user: "User") -> "EventQuerySet":
        """Same rule as posts: your own university only."""
        if user.is_platform_admin:
            return self
        if user.university_id is None:
            return self.none()
        return self.filter(university_id=user.university_id, organizer__is_active=True)


class Event(models.Model):
    university = models.ForeignKey(University, on_delete=models.CASCADE, related_name="events")
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="organized_events"
    )
    association = models.CharField(_("student association (optional)"), max_length=120, blank=True)
    title = models.CharField(_("title"), max_length=150)
    description = models.TextField(_("description"), max_length=3000, blank=True)
    location = models.CharField(_("place"), max_length=200)
    starts_at = models.DateTimeField(_("starts"))
    ends_at = models.DateTimeField(_("ends (optional)"), null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = EventQuerySet.as_manager()

    class Meta:
        ordering = ("starts_at",)
        verbose_name = _("event")
        verbose_name_plural = _("events")
        indexes: ClassVar = [models.Index(fields=("university", "starts_at"))]
        constraints: ClassVar = [
            models.CheckConstraint(
                condition=Q(ends_at__isnull=True) | Q(ends_at__gt=F("starts_at")),
                name="event_ends_after_it_starts",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def can_delete(self, user: "User") -> bool:
        return user.pk == self.organizer_id or user.is_platform_admin


class EventAttendance(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="event_attendance"
    )
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="attendance")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints: ClassVar = [
            models.UniqueConstraint(fields=("user", "event"), name="attend_event_once"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} → {self.event_id}"
