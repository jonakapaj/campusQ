"""Version keys for cached course lists.

The cached fragment holds only faculty names and course links: the same for every
viewer allowed to see that university, with nothing personal or question-related.
Any change to a course or faculty bumps the version, so the fragment is rebuilt.
"""

from typing import Any

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from universities.models import Course, Faculty


def _key(university_id: int) -> str:
    return f"courses_version:{university_id}"


def courses_version(university_id: int) -> int:
    return int(cache.get_or_set(_key(university_id), 1, timeout=None) or 1)


def bump(university_id: int) -> None:
    try:
        cache.incr(_key(university_id))
    except ValueError:
        cache.set(_key(university_id), 2, timeout=None)


@receiver([post_save, post_delete], sender=Course)
@receiver([post_save, post_delete], sender=Faculty)
def _changed(sender: Any, instance: Course | Faculty, **kwargs: Any) -> None:
    bump(instance.university_id)
