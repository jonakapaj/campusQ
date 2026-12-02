from typing import Any

from django import template

from accounts.models import User

register = template.Library()


@register.inclusion_tag("core/_user_badge.html")
def user_badge(person: User | None) -> dict[str, Any]:
    """The Verified Professor badge, or nothing.

    Computed only from a verified, not revoked ProfessorProfile (an admin's decision).
    Pass the *shown* author: for anonymous content that is None, so no badge.
    """
    if person is None or not person.is_verified_professor:
        return {"show": False}
    profile = person.professor_profile
    details = [
        profile.get_academic_title_display() if profile.academic_title else "",
        profile.faculty.name if profile.faculty else "",
    ]
    return {"show": True, "details": " · ".join(d for d in details if d)}
