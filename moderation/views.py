from django.contrib import messages
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from core.auth import AuthedRequest, admin_required, verified_required
from core.ratelimit import HOUR, ratelimit
from moderation import services
from moderation.forms import ReportForm
from moderation.models import Report
from posts.models import Answer, Comment, Post


def _find_target(
    request: AuthedRequest, kind: str, pk: int
) -> tuple[Post | Comment | Answer, Post]:
    """The reported item (visible to the reporter) and the post page to return to."""
    viewer = request.user
    if kind == "post":
        post = get_object_or_404(Post.objects.visible_to(viewer), pk=pk)
        return post, post
    if kind == "comment":
        comment = get_object_or_404(
            Comment.objects.visible_to(viewer).select_related("post"), pk=pk
        )
        return comment, comment.post
    if kind == "answer":
        answer = get_object_or_404(
            Answer.objects.visible_to(viewer).select_related("question"), pk=pk
        )
        return answer, answer.question
    raise Http404


@verified_required
@ratelimit("report", 10, HOUR)
def report(request: AuthedRequest, kind: str, pk: int) -> HttpResponse:
    # You can only report what you can see, and not your own content.
    target, post = _find_target(request, kind, pk)
    if target.author_id == request.user.pk:
        raise Http404
    form = ReportForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        new = form.save(commit=False)
        new.reporter = request.user
        setattr(new, kind, target)
        try:
            with transaction.atomic():
                new.save()
        except IntegrityError:
            messages.info(request, _("You already reported this. An admin will look at it."))
        else:
            messages.success(request, _("Thanks. An admin will review your report."))
        return redirect("post_detail", pk=post.pk)
    return render(request, "moderation/report.html", {"form": form, "target": target, "post": post})


@admin_required
def queue(request: AuthedRequest) -> HttpResponse:
    reports = Report.objects.filter(status=Report.Status.OPEN).select_related(
        "reporter",
        "post__author__professor_profile__faculty",
        "comment__author__professor_profile__faculty",
        "comment__post",
        "answer__author__professor_profile__faculty",
        "answer__question",
    )
    handled = (
        Report.objects.exclude(status=Report.Status.OPEN)
        .select_related("handled_by")
        .order_by("-handled_at")[:20]
    )
    return render(request, "moderation/queue.html", {"reports": reports, "handled": handled})


@require_POST
@admin_required
def act(request: AuthedRequest, pk: int) -> HttpResponse:
    rep = get_object_or_404(Report.objects.filter(status=Report.Status.OPEN), pk=pk)
    action = request.POST.get("action")
    if action == "hide":
        services.hide(rep, request.user)
        messages.success(request, _("The content is now hidden."))
    elif action == "suspend":
        try:
            services.suspend_author(rep, request.user)
        except PermissionError:
            messages.error(request, _("Admins can't be suspended here."))
        else:
            messages.success(request, _("The author is suspended and the content hidden."))
    elif action == "dismiss":
        services.dismiss(rep, request.user)
        messages.success(request, _("Report dismissed."))
    return redirect("moderation_queue")
