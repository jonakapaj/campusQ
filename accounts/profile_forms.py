from typing import Any, ClassVar

from django import forms
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from accounts.models import ProfessorProfile, StudentProfile, User
from core.images import avatar_variants
from universities.models import Faculty


def _limit_faculty(form: forms.ModelForm[Any], user: User) -> None:
    faculty = form.fields["faculty"]
    if isinstance(faculty, forms.ModelChoiceField):
        # Only faculties of the user's own university; anything else is an invalid choice.
        faculty.queryset = Faculty.objects.filter(university=user.university)
        faculty.empty_label = _("Not set")


class ProfileForm(forms.ModelForm[User]):
    """Fields every user edits. Role, email, university and verification never are."""

    photo = forms.FileField(
        label=_("Photo"),
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        help_text=_("JPEG, PNG or WebP, up to 5 MB. It is cropped to a square."),
    )
    remove_photo = forms.BooleanField(label=_("Remove my photo"), required=False)

    class Meta:
        model = User
        fields = ("display_name", "bio")
        labels: ClassVar[dict[str, Promise]] = {
            "display_name": _("Your name"),
            "bio": _("About you"),
        }
        help_texts: ClassVar[dict[str, Promise]] = {
            "bio": _("Up to 500 characters. Everyone signed in to CampusQ can see it."),
        }
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "bio": forms.Textarea(attrs={"rows": 4, "maxlength": 500})
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.processed_photo: Any = None
        if not self.instance.avatar:
            del self.fields["remove_photo"]

    def clean_photo(self) -> Any:
        upload = self.cleaned_data.get("photo")
        self.processed_photo = avatar_variants(upload) if upload else None
        return upload

    def clean_display_name(self) -> str:
        name: str = " ".join(self.cleaned_data["display_name"].split())
        if not name:
            raise forms.ValidationError(_("Please enter your name."))
        return name

    def save(self, commit: bool = True) -> User:
        user = super().save(commit=False)
        if self.processed_photo is not None or self.cleaned_data.get("remove_photo"):
            for old in (user.avatar, user.avatar_small):
                if old:
                    old.delete(save=False)
            full, small = self.processed_photo or ("", "")
            user.avatar, user.avatar_small = full, small
        if commit:
            user.save()
        return user


class StudentProfileForm(forms.ModelForm[StudentProfile]):
    class Meta:
        model = StudentProfile
        fields = ("faculty", "study_program", "year")
        labels: ClassVar[dict[str, Promise]] = {
            "faculty": _("Faculty"),
            "study_program": _("Study program"),
            "year": _("Year of study"),
        }
        help_texts: ClassVar[dict[str, Promise]] = {
            "study_program": _("For example: Computer Science, Law, Medicine."),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _limit_faculty(self, self.instance.user)


class ProfessorProfileForm(forms.ModelForm[ProfessorProfile]):
    """Verification and courses taught are set by admins, never here."""

    class Meta:
        model = ProfessorProfile
        fields = ("academic_title", "faculty", "department", "office", "office_hours")
        labels: ClassVar[dict[str, Promise]] = {
            "academic_title": _("Academic title"),
            "faculty": _("Faculty"),
            "department": _("Department"),
            "office": _("Office"),
            "office_hours": _("Office hours"),
        }
        help_texts: ClassVar[dict[str, Promise]] = {
            "office_hours": _("e.g. Tuesday 10:00-12:00"),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _limit_faculty(self, self.instance.user)
        title = self.fields["academic_title"]
        if isinstance(title, forms.TypedChoiceField):
            title.choices = [("", _("Not set")), *ProfessorProfile.Title.choices]


def role_form(user: User, data: Any = None) -> StudentProfileForm | ProfessorProfileForm | None:
    """The profile form for the user's role (admins have none)."""
    if user.role == User.Role.STUDENT:
        profile, _created = StudentProfile.objects.get_or_create(user=user)
        return StudentProfileForm(data, instance=profile)
    if user.role == User.Role.PROFESSOR and hasattr(user, "professor_profile"):
        return ProfessorProfileForm(data, instance=user.professor_profile)
    return None


class DeleteAccountForm(forms.Form):
    password = forms.CharField(
        label=_("Your password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    confirm = forms.BooleanField(
        label=_("I understand that this deletes everything and can't be undone.")
    )

    def __init__(self, *args: Any, user: User, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self) -> str:
        password: str = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError(_("Incorrect password."))
        return password
