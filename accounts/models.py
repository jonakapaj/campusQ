from typing import Any, ClassVar

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ObjectDoesNotExist
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from universities.models import Course, Faculty, University

# Medicine has 6 years; bachelor 3, master 2.
MAX_STUDY_YEAR = 6


class UserManager(BaseUserManager["User"]):
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email: str | None) -> str:
        # Django only lowercases the domain. Lowercase it all so "Ana@UNITIR.edu.al" and
        # "ana@unitir.edu.al" can't become two accounts.
        return (email or "").strip().lower()

    def get_by_natural_key(self, username: str | None) -> "User":
        return self.get(email=self.normalize_email(username))

    def create_user(self, email: str, password: str | None = None, **extra: Any) -> "User":
        if not email:
            raise ValueError("Users must have an email address")
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra: Any) -> "User":
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("role", User.Role.ADMIN)
        return self.create_user(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        STUDENT = "STUDENT", _("Student")
        PROFESSOR = "PROFESSOR", _("Professor")
        ADMIN = "ADMIN", _("Admin")

    class ProfessorStatus(models.TextChoices):
        NONE = "NONE", _("None")
        PENDING = "PENDING", _("Pending")
        VERIFIED = "VERIFIED", _("Verified")
        REJECTED = "REJECTED", _("Rejected")

    email = models.EmailField(_("email address"), unique=True)
    display_name = models.CharField(_("display name"), max_length=60)
    role = models.CharField(_("role"), max_length=10, choices=Role.choices, default=Role.STUDENT)
    professor_status = models.CharField(
        _("professor status"),
        max_length=10,
        choices=ProfessorStatus.choices,
        default=ProfessorStatus.NONE,
    )
    university = models.ForeignKey(
        University,
        on_delete=models.PROTECT,  # deleting a university must never delete its members
        null=True,
        blank=True,
        related_name="members",
        verbose_name=_("university"),
    )
    # Profile. Faculty must belong to the user's university (enforced in ProfileForm).
    faculty = models.ForeignKey(
        Faculty,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="members",
        verbose_name=_("faculty"),
    )
    field_of_study = models.CharField(_("field of study"), max_length=100, blank=True)
    year = models.PositiveSmallIntegerField(
        _("year of study"),
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_STUDY_YEAR)],
    )
    bio = models.TextField(_("bio"), max_length=500, blank=True)
    avatar = models.ImageField(_("photo"), upload_to="avatars/", blank=True)

    is_active = models.BooleanField(_("active"), default=True)
    is_staff = models.BooleanField(
        _("staff status"),
        default=False,
        help_text=_("Can log in to this admin site."),
    )
    date_joined = models.DateTimeField(_("date joined"), default=timezone.now)

    objects: ClassVar[UserManager] = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = ["display_name"]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        constraints: ClassVar = [
            # Only professors can be verified professors, whatever code path sets the fields.
            models.CheckConstraint(
                condition=~Q(professor_status="VERIFIED") | Q(role="PROFESSOR"),
                name="verified_professor_has_professor_role",
            ),
            models.CheckConstraint(
                condition=Q(year__isnull=True) | Q(year__gte=1, year__lte=MAX_STUDY_YEAR),
                name="user_year_in_range",
            ),
            models.CheckConstraint(
                condition=Q(role__in=["STUDENT", "PROFESSOR", "ADMIN"]), name="user_role_is_valid"
            ),
            # Target of the profiles' composite foreign keys (see migration 0005): a
            # profile's (user, role) must match the user's own (id, role).
            models.UniqueConstraint(fields=("id", "role"), name="user_id_role_unique"),
        ]

    def __str__(self) -> str:
        return self.email

    def clean(self) -> None:
        super().clean()
        self.email = UserManager.normalize_email(self.email)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.email = UserManager.normalize_email(self.email)
        super().save(*args, **kwargs)

    def get_full_name(self) -> str:
        return self.display_name or self.email

    def get_short_name(self) -> str:
        return self.get_full_name()

    @property
    def initials(self) -> str:
        """Up to two letters for the avatar circle, e.g. "Ëngjëll Çela" -> "ËÇ"."""
        words = self.get_full_name().split()
        return "".join(w[0] for w in words[:2]).upper() or "?"

    @property
    def is_platform_admin(self) -> bool:
        """Runs moderation and professor review. Never derived from client input."""
        return self.is_active and (self.is_superuser or self.role == self.Role.ADMIN)

    @property
    def is_verified_professor(self) -> bool:
        """Only from a verified, not revoked ProfessorProfile. Never from user input.

        Querysets that show people must select_related("professor_profile").
        """
        if self.role != self.Role.PROFESSOR:
            return False
        try:
            profile = self.professor_profile
        except ObjectDoesNotExist:
            return False
        return profile.is_verified

    def teaches(self, course_id: int | None) -> bool:
        """A verified professor assigned to this course (by an admin)."""
        return (
            course_id is not None
            and self.is_verified_professor
            and self.professor_profile.courses_taught.filter(pk=course_id).exists()
        )


def user_display(user: User) -> str:
    """How allauth names a user in messages (ACCOUNT_USER_DISPLAY)."""
    return user.get_full_name()


class ProfessorRequest(models.Model):
    """A student's claim to be a professor, reviewed by a platform admin."""

    class Status(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        APPROVED = "APPROVED", _("Approved")
        REJECTED = "REJECTED", _("Rejected")

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="professor_requests")
    title = models.CharField(_("title and department"), max_length=200)
    message = models.TextField(_("message"), max_length=2000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(_("note to the user"), max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)
        verbose_name = _("professor request")
        verbose_name_plural = _("professor requests")
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=("user",),
                condition=Q(status="PENDING"),
                name="one_pending_professor_request",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} ({self.status})"


class StudentProfile(models.Model):
    """Student-only data. Exactly one per STUDENT user (enforced by the database)."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, primary_key=True, related_name="student_profile"
    )
    role = models.CharField(max_length=10, default=User.Role.STUDENT, editable=False)
    faculty = models.ForeignKey(
        Faculty,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="students",
        verbose_name=_("faculty"),
    )
    study_program = models.CharField(_("study program"), max_length=100, blank=True)
    year = models.PositiveSmallIntegerField(
        _("year of study"),
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_STUDY_YEAR)],
    )
    enrolled_courses = models.ManyToManyField(
        Course, blank=True, related_name="enrolled_students", verbose_name=_("my courses")
    )

    class Meta:
        verbose_name = _("student profile")
        verbose_name_plural = _("student profiles")
        constraints: ClassVar = [
            models.CheckConstraint(condition=Q(role="STUDENT"), name="student_profile_role"),
            models.CheckConstraint(
                condition=Q(year__isnull=True) | Q(year__gte=1, year__lte=MAX_STUDY_YEAR),
                name="student_year_in_range",
            ),
        ]

    def __str__(self) -> str:
        return str(self.user)


class ProfessorProfile(models.Model):
    """Professor-only data. The badge depends on verified_at/revoked_at, set only by admins."""

    class Title(models.TextChoices):
        PROF_DR = "PROF_DR", _("Prof. Dr.")
        PROF_ASOC = "PROF_ASOC", _("Prof. Asoc. Dr.")
        DR = "DR", _("Dr.")
        DOC = "DOC", _("Doc.")
        MSC = "MSC", _("MSc.")
        LECTURER = "LECTURER", _("Lecturer")

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, primary_key=True, related_name="professor_profile"
    )
    role = models.CharField(max_length=10, default=User.Role.PROFESSOR, editable=False)
    academic_title = models.CharField(
        _("academic title"), max_length=10, choices=Title.choices, blank=True
    )
    faculty = models.ForeignKey(
        Faculty,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="professors",
        verbose_name=_("faculty"),
    )
    department = models.CharField(_("department"), max_length=150, blank=True)
    office = models.CharField(_("office"), max_length=100, blank=True)
    office_hours = models.CharField(_("office hours"), max_length=150, blank=True)
    courses_taught = models.ManyToManyField(
        Course, blank=True, related_name="professor_profiles", verbose_name=_("courses taught")
    )
    verified_at = models.DateTimeField(_("verified at"), null=True, blank=True)
    verified_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    revoked_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        verbose_name = _("professor profile")
        verbose_name_plural = _("professor profiles")
        constraints: ClassVar = [
            models.CheckConstraint(condition=Q(role="PROFESSOR"), name="professor_profile_role"),
            models.CheckConstraint(
                condition=Q(revoked_at__isnull=True) | Q(verified_at__isnull=False),
                name="only_verified_professors_can_be_revoked",
            ),
        ]

    def __str__(self) -> str:
        return str(self.user)

    @property
    def is_verified(self) -> bool:
        return self.verified_at is not None and self.revoked_at is None
