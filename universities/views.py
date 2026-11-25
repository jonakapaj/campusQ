from django.db.models import Count, Prefetch
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from accounts.models import User
from core.auth import AuthedRequest, verified_required
from posts.queries import feed_posts
from social.services import course_follow_context
from universities.caching import courses_version
from universities.models import Course, Faculty, University


@verified_required
def university_list(request: AuthedRequest) -> HttpResponse:
    universities = (
        University.objects.visible_to(request.user)
        .annotate(
            member_count=Count("members", distinct=True),
            course_count=Count("courses", distinct=True),
        )
        .order_by("name")
    )
    return render(request, "universities/list.html", {"universities": universities})


@verified_required
def university_detail(request: AuthedRequest, pk: int) -> HttpResponse:
    university = get_object_or_404(University.objects.visible_to(request.user), pk=pk)
    # Two queries for every faculty and its courses, instead of one per faculty.
    faculties = Faculty.objects.filter(university=university).prefetch_related(
        Prefetch("courses", queryset=Course.objects.order_by("name"))
    )
    unassigned = Course.objects.filter(university=university, faculty__isnull=True)
    return render(
        request,
        "universities/detail.html",
        {
            "university": university,
            "faculties": faculties,
            "unassigned_courses": unassigned,
            "member_count": university.members.filter(is_active=True).count(),
            "courses_version": courses_version(university.pk),
        },
    )


@verified_required
def course_detail(request: AuthedRequest, pk: int) -> HttpResponse:
    course = get_object_or_404(
        Course.objects.filter(
            university__in=University.objects.visible_to(request.user)
        ).select_related("university", "faculty"),
        pk=pk,
    )
    professors = (
        User.objects.filter(
            is_active=True,
            role=User.Role.PROFESSOR,
            professor_profile__courses_taught=course,
            professor_profile__verified_at__isnull=False,
            professor_profile__revoked_at__isnull=True,
        )
        .select_related("professor_profile__faculty")
        .order_by("display_name")
    )
    # Other universities' members see the course but none of its posts.
    posts = feed_posts(request.user).filter(course=course)[:30]
    context = {
        **course_follow_context(request.user, course),
        "professors": professors,
        "posts": posts,
        "is_member": request.user.university_id == course.university_id,
        "new_post_url": f"{reverse('post_create')}?course={course.pk}",
    }
    return render(request, "universities/course.html", context)
