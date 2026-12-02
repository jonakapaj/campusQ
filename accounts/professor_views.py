from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts import professors
from accounts.models import ProfessorRequest
from accounts.professor_forms import ProfessorRequestForm, ReviewForm
from core.auth import AuthedRequest, admin_required, verified_required
from core.ratelimit import DAY, ratelimit


@verified_required
@ratelimit("professor_request", 3, DAY)
def professor_request(request: AuthedRequest) -> HttpResponse:
    user = request.user
    form = ProfessorRequestForm(request.POST or None)
    if request.method == "POST" and professors.can_request(user) and form.is_valid():
        professors.submit_request(
            user, title=form.cleaned_data["title"], message=form.cleaned_data["message"]
        )
        messages.success(request, _("Thanks! An admin will review your request."))
        return redirect("professor_request")
    return render(
        request,
        "accounts/professor_request.html",
        {
            "form": form,
            "can_request": professors.can_request(user),
            "latest_request": professors.latest_request(user),
        },
    )


@admin_required
def review_list(request: AuthedRequest) -> HttpResponse:
    pending = ProfessorRequest.objects.filter(
        status=ProfessorRequest.Status.PENDING
    ).select_related("user", "user__university", "user__student_profile__faculty")
    items = [(r, ReviewForm(candidate=r.user, prefix=f"r{r.pk}")) for r in pending]
    recent = (
        ProfessorRequest.objects.exclude(status=ProfessorRequest.Status.PENDING)
        .select_related("user", "reviewed_by")
        .order_by("-reviewed_at")[:20]
    )
    return render(request, "accounts/review_professors.html", {"items": items, "recent": recent})


@require_POST
@admin_required
def review_decide(request: AuthedRequest, pk: int) -> HttpResponse:
    req = get_object_or_404(
        ProfessorRequest.objects.select_related("user"),
        pk=pk,
        status=ProfessorRequest.Status.PENDING,
    )
    form = ReviewForm(request.POST, candidate=req.user, prefix=f"r{req.pk}")
    if form.is_valid():
        if form.cleaned_data["decision"] == "approve":
            professors.approve(req, admin=request.user, courses=form.cleaned_data["courses"])
            messages.success(request, _("Approved."))
        else:
            professors.reject(req, admin=request.user, note=form.cleaned_data["note"])
            messages.success(request, _("Rejected."))
    return redirect("review_professors")
