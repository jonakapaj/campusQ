from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import BaseUserCreationForm
from django.contrib.auth.forms import UserChangeForm as DjangoUserChangeForm
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from accounts import professors
from accounts.models import ProfessorProfile, ProfessorRequest, StudentProfile, User


class UserCreationForm(BaseUserCreationForm[User]):
    class Meta:
        model = User
        fields = ("email", "display_name")


class UserChangeForm(DjangoUserChangeForm[User]):
    class Meta:
        model = User
        fields = "__all__"


@admin.register(User)
# django-stubs bounds UserAdmin to AbstractUser; ours is AbstractBaseUser + PermissionsMixin.
class UserAdmin(DjangoUserAdmin[User]):  # type: ignore[type-var]
    form = UserChangeForm
    add_form = UserCreationForm
    ordering = ("email",)
    list_display = ("email", "display_name", "university", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active", "university__status")
    list_select_related = ("university",)  # avoids one query per row for the column
    search_fields = ("email", "display_name")
    autocomplete_fields = ("university",)
    readonly_fields = ("last_login", "date_joined")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Profile"), {"fields": ("display_name", "university", "bio", "avatar")}),
        # Changing the role here must come with the matching profile (the database
        # refuses a profile that doesn't match the role). Prefer the review page.
        (_("Role"), {"fields": ("role",)}),
        (
            _("Permissions"),
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "display_name", "password1", "password2"),
            },
        ),
    )


@admin.register(ProfessorRequest)
class ProfessorRequestAdmin(admin.ModelAdmin[ProfessorRequest]):
    list_display = ("user", "title", "status", "reviewed_by", "created_at")
    list_filter = ("status",)
    list_select_related = ("user", "reviewed_by")
    search_fields = ("user__email", "user__display_name", "title")
    raw_id_fields = ("user", "reviewed_by")


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin[StudentProfile]):
    list_display = ("user", "faculty", "study_program", "year")
    list_filter = ("faculty__university", "faculty", "year")
    list_select_related = ("user", "faculty")
    search_fields = ("user__email", "user__display_name", "study_program")
    autocomplete_fields = ("faculty",)
    raw_id_fields = ("user",)
    filter_horizontal = ("enrolled_courses",)


class VerifiedFilter(admin.SimpleListFilter):
    title = _("verification")
    parameter_name = "verified"

    def lookups(self, request: HttpRequest, model_admin: object) -> list[tuple[str, str]]:
        return [
            ("yes", str(_("Verified"))),
            ("revoked", str(_("Revoked"))),
            ("no", str(_("Not verified"))),
        ]

    def queryset(
        self, request: HttpRequest, queryset: QuerySet[ProfessorProfile]
    ) -> QuerySet[ProfessorProfile]:
        if self.value() == "yes":
            return queryset.filter(verified_at__isnull=False, revoked_at__isnull=True)
        if self.value() == "revoked":
            return queryset.filter(revoked_at__isnull=False)
        if self.value() == "no":
            return queryset.filter(verified_at__isnull=True)
        return queryset


@admin.register(ProfessorProfile)
class ProfessorProfileAdmin(admin.ModelAdmin[ProfessorProfile]):
    list_display = ("user", "academic_title", "faculty", "verified_at", "revoked_at")
    list_filter = (VerifiedFilter, "academic_title", "faculty__university", "faculty")
    list_select_related = ("user", "faculty")
    search_fields = ("user__email", "user__display_name", "department")
    autocomplete_fields = ("faculty",)
    raw_id_fields = ("user",)
    filter_horizontal = ("courses_taught",)
    readonly_fields = ("verified_at", "verified_by", "revoked_at", "revoked_by")
    actions = ("revoke", "restore")

    @admin.action(description=_("Revoke verification (removes the badge)"))
    def revoke(self, request: HttpRequest, queryset: QuerySet[ProfessorProfile]) -> None:
        for profile in queryset:
            professors.revoke(profile, admin=request.user)  # type: ignore[arg-type]
        self.message_user(request, _("Revoked."), messages.SUCCESS)

    @admin.action(description=_("Restore verification"))
    def restore(self, request: HttpRequest, queryset: QuerySet[ProfessorProfile]) -> None:
        for profile in queryset:
            professors.restore(profile, admin=request.user)  # type: ignore[arg-type]
        self.message_user(request, _("Restored."), messages.SUCCESS)
