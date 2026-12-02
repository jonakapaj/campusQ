from typing import Any

import factory
from allauth.account.models import EmailAddress
from django.utils import timezone

from accounts.models import ProfessorProfile, StudentProfile, User
from posts.models import Post
from universities.models import Course, Faculty, University, UniversityDomain


class UniversityFactory(factory.django.DjangoModelFactory[University]):
    class Meta:
        model = University

    name = factory.Sequence(lambda n: f"Universiteti {n}")
    short_name = factory.Sequence(lambda n: f"U{n}")
    city = "Tiranë"
    status = University.Status.ACTIVE


class UniversityDomainFactory(factory.django.DjangoModelFactory[UniversityDomain]):
    class Meta:
        model = UniversityDomain

    domain = factory.Sequence(lambda n: f"uni{n}.edu.al")
    university = factory.SubFactory(UniversityFactory)


class FacultyFactory(factory.django.DjangoModelFactory[Faculty]):
    class Meta:
        model = Faculty

    university = factory.SubFactory(UniversityFactory)
    name = factory.Sequence(lambda n: f"Fakulteti {n}")


class UserFactory(factory.django.DjangoModelFactory[User]):
    class Meta:
        model = User
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"student{n}@unitir.edu.al")
    display_name = "Ana Hoxha"
    password = factory.django.Password("correct-horse-battery")

    @classmethod
    def _create(cls, model_class: type[User], *args: Any, **kwargs: Any) -> User:
        # Student fields live on StudentProfile (created by a signal for students).
        student = {k: kwargs.pop(k) for k in ("faculty", "study_program", "year") if k in kwargs}
        user: User = super()._create(model_class, *args, **kwargs)
        if student:
            StudentProfile.objects.filter(user=user).update(**student)
            user.refresh_from_db()
        return user

    @factory.post_generation
    def verified(obj: User, create: bool, extracted: bool | None, **kwargs: Any) -> None:  # noqa: N805
        if create and extracted is not False:
            EmailAddress.objects.create(user=obj, email=obj.email, primary=True, verified=True)


class CourseFactory(factory.django.DjangoModelFactory[Course]):
    class Meta:
        model = Course
        skip_postgeneration_save = True

    university = factory.SubFactory(UniversityFactory)
    name = factory.Sequence(lambda n: f"Lënda {n}")
    code = factory.Sequence(lambda n: f"INF{100 + n}")


def professor(**kwargs: Any) -> User:
    """A verified professor (as if an admin approved their request)."""
    user = UserFactory.create(role=User.Role.PROFESSOR, **kwargs)
    ProfessorProfile.objects.create(user=user, verified_at=timezone.now())
    return user


def unverified_professor(**kwargs: Any) -> User:
    """Role PROFESSOR but never verified (or verification pending): no badge, no powers."""
    user = UserFactory.create(role=User.Role.PROFESSOR, **kwargs)
    ProfessorProfile.objects.create(user=user)
    return user


def teach(prof: User, course: Course) -> None:
    prof.professor_profile.courses_taught.add(course)


class PostFactory(factory.django.DjangoModelFactory[Post]):
    class Meta:
        model = Post

    author = factory.SubFactory(UserFactory, university=factory.SubFactory(UniversityFactory))
    university = factory.LazyAttribute(lambda o: o.author.university)
    body = "Përshëndetje nga **CampusQ**!"
