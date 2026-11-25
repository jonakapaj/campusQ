from django.contrib import messages
from django.contrib.auth import logout
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from accounts.models import User
from accounts.profile_forms import DeleteAccountForm, ProfileForm, role_form
from core.auth import AuthedRequest, verified_required
from core.ratelimit import HOUR, ratelimit
from posts.models import Answer, Post
from posts.queries import feed_posts
from social.services import user_follow_context
from universities.models import Course, University


@verified_required
def profile(request: AuthedRequest, pk: int) -> HttpResponse:
    # One query: university and both role profiles (with their faculty) are joined in.
    person = get_object_or_404(
        User.objects.filter(is_active=True).select_related(
            "university", "student_profile__faculty", "professor_profile__faculty"
        ),
        pk=pk,
    )
    viewer = request.user
    context = user_follow_context(viewer, person)
    visible_unis = University.objects.visible_to(viewer)
    if person.role == User.Role.PROFESSOR and person.is_verified_professor:
        courses = person.professor_profile.courses_taught.filter(university__in=visible_unis)
    elif person.role == User.Role.STUDENT:
        courses = person.student_profile.enrolled_courses.filter(university__in=visible_unis)
    else:
        courses = Course.objects.none()
    # Only what the viewer could see anyway, and never anonymous questions: a profile
    # must not connect a person to a question they asked anonymously.
    authored = feed_posts(viewer).filter(author=person, is_anonymous=False)
    context.update(
        courses=courses.select_related("university").order_by("name")[:20],
        posts=authored.filter(kind=Post.Kind.POST).order_by("-created_at")[:5],
        questions=authored.filter(kind=Post.Kind.QUESTION).order_by("-created_at")[:5],
        answers=(
            Answer.objects.visible_to(viewer)
            .filter(author=person)
            .exclude(question__is_anonymous=True, question__author=person)
            .select_related("question")
            .order_by("-created_at")[:5]
        ),
        same_university=viewer.university_id == person.university_id or viewer.is_platform_admin,
    )
    return render(request, "accounts/profile.html", context)


@verified_required
def profile_edit(request: AuthedRequest) -> HttpResponse:
    data = request.POST or None
    form = ProfileForm(data, request.FILES or None, instance=request.user)
    extra = role_form(request.user, data)
    if request.method == "POST" and form.is_valid() and (extra is None or extra.is_valid()):
        form.save()
        if extra is not None:
            extra.save()
        messages.success(request, _("Your profile was saved."))
        return redirect("profile", pk=request.user.pk)
    return render(request, "accounts/profile_edit.html", {"form": form, "role_form": extra})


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
