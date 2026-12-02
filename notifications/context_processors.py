from django.http import HttpRequest

from notifications.models import Notification


def unread(request: HttpRequest) -> dict[str, int]:
    """Unread count for the header bell: one indexed COUNT for signed-in users."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    unread = Notification.objects.visible_to(user).filter(is_read=False).count()
    return {"unread_notifications": unread}
