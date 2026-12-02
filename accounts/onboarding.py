"""The three welcome steps for new students: faculty, courses, people.

Every step can be skipped; finishing or skipping sets User.onboarded_at.
"""

from django import forms
from django.contrib import messages
from django.db.models import Case, IntegerField, Q, Value, When
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from accounts.models import StudentProfile, User
from accounts.profile_forms import StudentProfileForm
from core.auth import AuthedRequest, verified_required
from notifications import services as notify
from social.models import CourseFollow, UserFollow
from universities.models import Course

STEPS = 3


def needs_onboarding(user: User) -> bool:
    return user.role == User.Role.STUDENT and user.onboarded_at is None


def _finish(user: User) -> None:
    User.objects.filter(pk=user.pk, onboarded_at__isnull=True).update(onboarded_at=timezone.now())


def _course_choices(user: User, profile: StudentProfile) -> list[Course]:
    # The student's faculty first, then the rest of their university.
    return list(
        Course.objects.filter(university=user.university)
        .annotate(
            mine=Case(
                When(faculty_id=profile.faculty_id, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by("mine", "name")[:60]
    )


def _people_choices(user: User, profile: StudentProfile) -> list[User]:
    courses = profile.enrolled_courses.all()
    already = UserFollow.objects.filter(follower=user).values("followed")
    teachers = Q(
        role=User.Role.PROFESSOR,
        professor_profile__verified_at__isnull=False,
        professor_profile__revoked_at__isnull=True,
        professor_profile__courses_taught__in=courses,
    )
    classmates = Q(role=User.Role.STUDENT, student_profile__faculty_id=profile.faculty_id) & ~Q(
        student_profile__faculty_id=None
    )
    return list(
        User.objects.filter(is_active=True, university=user.university)
        .filter(teachers | classmates)
        .exclude(pk=user.pk)
        .exclude(pk__in=already)
        .select_related("professor_profile__faculty", "student_profile__faculty")
        .distinct()
        .order_by("-role", "display_name")[:12]  # professors first
    )


class PickForm(forms.Form):
    picked = forms.MultipleChoiceField(required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args: object, choices: list[tuple[int, str]], **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        field = self.fields["picked"]
        if isinstance(field, forms.MultipleChoiceField):
            field.choices = [(str(pk), label) for pk, label in choices]


@verified_required
def onboarding(request: AuthedRequest, step: int) -> HttpResponse:
    user = request.user
    if not needs_onboarding(user) and not request.GET.get("again"):
        return redirect("home")
    if not 1 <= step <= STEPS:
        raise Http404
    profile, _created = StudentProfile.objects.get_or_create(user=user)
    data = request.POST or None
    context: dict[str, object] = {"step": step, "steps": STEPS}

    if step == 1:
        form = StudentProfileForm(data, instance=profile)
        if request.method == "POST" and form.is_valid():
            form.save()
            return redirect("onboarding", step=2)
        context["form"] = form
    elif step == 2:
        courses = _course_choices(user, profile)
        pick = PickForm(data, choices=[(c.pk, str(c)) for c in courses])
        if request.method == "POST" and pick.is_valid():
            # Only courses that were offered (the user's own university) count.
            chosen = [c for c in courses if str(c.pk) in pick.cleaned_data["picked"]]
            profile.enrolled_courses.set(chosen)
            for course in chosen:
                CourseFollow.objects.get_or_create(user=user, course=course)
            if request.GET.get("again"):  # editing courses later, from the profile
                messages.success(request, _("Saved."))
                return redirect("profile", pk=user.pk)
            return redirect("onboarding", step=3)
        context.update(
            courses=courses,
            selected={str(pk) for pk in profile.enrolled_courses.values_list("pk", flat=True)},
        )
    else:
        people = _people_choices(user, profile)
        pick = PickForm(data, choices=[(p.pk, p.display_name) for p in people])
        if request.method == "POST" and pick.is_valid():
            for person in people:
                if str(person.pk) in pick.cleaned_data["picked"]:
                    _obj, created = UserFollow.objects.get_or_create(follower=user, followed=person)
                    if created:
                        notify.followed(user, person)
            _finish(user)
            messages.success(request, _("You're all set. Welcome to CampusQ!"))
            return redirect("home")
        context["people"] = people
    return render(request, "accounts/onboarding.html", context)


@require_POST
@verified_required
def onboarding_skip(request: AuthedRequest) -> HttpResponse:
    _finish(request.user)
    return redirect("home")
