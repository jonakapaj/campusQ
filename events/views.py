from datetime import timedelta

from django.contrib import messages
from django.db.models import Count, Exists, OuterRef
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from core.auth import AuthedRequest, verified_required
from core.ratelimit import DAY, MINUTE, ratelimit
from events.forms import EventForm
from events.models import Event, EventAttendance, EventQuerySet


def _events(request: AuthedRequest) -> EventQuerySet:
    return (
        Event.objects.visible_to(request.user)
        .select_related("organizer__professor_profile__faculty")
        .annotate(
            going_count=Count("attendance", distinct=True),
            going=Exists(EventAttendance.objects.filter(event=OuterRef("pk"), user=request.user)),
        )
    )


def upcoming(request: AuthedRequest) -> EventQuerySet:
    # Still listed for a few hours after starting, so "now" events don't vanish.
    # Explicit order_by: Meta.ordering is dropped once Count() adds a GROUP BY.
    return (
        _events(request)
        .filter(starts_at__gte=timezone.now() - timedelta(hours=3))
        .order_by("starts_at")
    )


@verified_required
def event_list(request: AuthedRequest) -> HttpResponse:
    return render(request, "events/list.html", {"events": upcoming(request)[:50]})


@verified_required
@ratelimit("event", 5, DAY)
def event_create(request: AuthedRequest) -> HttpResponse:
    if request.user.university is None:
        raise Http404
    form = EventForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        event = form.save(commit=False)
        event.organizer = request.user
        event.university = request.user.university
        event.save()
        EventAttendance.objects.create(user=request.user, event=event)
        return redirect("event_detail", pk=event.pk)
    return render(request, "events/form.html", {"form": form})


@verified_required
def event_detail(request: AuthedRequest, pk: int) -> HttpResponse:
    event = get_object_or_404(_events(request), pk=pk)
    return render(request, "events/detail.html", {"event": event})


@require_POST
@verified_required
@ratelimit("interact", 120, 10 * MINUTE)
def event_attend(request: AuthedRequest, pk: int) -> HttpResponse:
    event = get_object_or_404(Event.objects.visible_to(request.user), pk=pk)
    if request.POST.get("going") == "1":
        EventAttendance.objects.get_or_create(user=request.user, event=event)
    else:
        EventAttendance.objects.filter(user=request.user, event=event).delete()
    if request.headers.get("HX-Request") == "true":
        return render(
            request, "events/_going.html", {"event": get_object_or_404(_events(request), pk=pk)}
        )
    return redirect("event_detail", pk=event.pk)


@require_POST
@verified_required
def event_delete(request: AuthedRequest, pk: int) -> HttpResponse:
    event = get_object_or_404(Event.objects.visible_to(request.user), pk=pk)
    if not event.can_delete(request.user):
        raise Http404
    event.delete()
    messages.success(request, _("Deleted."))
    return redirect("event_list")
