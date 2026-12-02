from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.auth import AuthedRequest, verified_required
from core.pagination import keyset_page, more_url
from notifications.models import Notification


@verified_required
def notification_list(request: AuthedRequest) -> HttpResponse:
    notes = Notification.objects.visible_to(request.user).select_related(
        "actor__professor_profile__faculty", "post"
    )
    page = keyset_page(notes, request.GET.get("cursor"), 30)
    next_url = more_url(page)
    template = (
        "notifications/_items.html"
        if request.headers.get("HX-Request") == "true"
        else "notifications/list.html"
    )
    # Render first with the unread highlight, then mark these as read.
    response = render(request, template, {"items": page.items, "more_url": next_url})
    unread = [n.pk for n in page.items if not n.is_read]
    Notification.objects.filter(pk__in=unread).update(is_read=True)
    return response


@require_POST
@verified_required
def mark_all_read(request: AuthedRequest) -> HttpResponse:
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    return redirect("notification_list")


@verified_required
def badge(request: AuthedRequest) -> HttpResponse:
    """Polled by the header bell (HTMX, every 30 s while the tab is visible)."""
    unread = Notification.objects.visible_to(request.user).filter(is_read=False).count()
    response = render(request, "notifications/_badge.html", {"unread_notifications": unread})
    response["Cache-Control"] = "no-store"
    return response
