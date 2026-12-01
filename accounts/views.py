from django.contrib import messages
from django.contrib.auth import logout
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from accounts.models import User
from accounts.profile_forms import DeleteAccountForm, ProfileForm
from core.auth import AuthedRequest, verified_required
from core.ratelimit import HOUR, ratelimit
from social.services import user_follow_context


@verified_required
def profile(request: AuthedRequest, pk: int) -> HttpResponse:
    # One query: university and faculty are joined in. Suspended users are hidden.
    person = get_object_or_404(
        User.objects.filter(is_active=True).select_related("university", "faculty"), pk=pk
    )
    context = user_follow_context(request.user, person)
    return render(request, "accounts/profile.html", context)


@verified_required
def profile_edit(request: AuthedRequest) -> HttpResponse:
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Your profile was saved."))
        return redirect("profile", pk=request.user.pk)
    return render(request, "accounts/profile_edit.html", {"form": form})


@verified_required
@ratelimit("delete_account", 5, HOUR)  # password guesses
def delete_account(request: AuthedRequest) -> HttpResponse:
    form = DeleteAccountForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        user = request.user
        logout(request)
        # Cascades to posts (and their files), comments, answers, likes, votes,
        # follows and professor requests. Reports they filed stay, without them.
        user.delete()
        messages.success(request, _("Your account and everything you posted were deleted."))
        return redirect("home")
    return render(request, "accounts/delete_account.html", {"form": form})
