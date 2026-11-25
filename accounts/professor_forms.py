from typing import Any, ClassVar

from django import forms
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from accounts.models import ProfessorRequest, User
from universities.models import Course


class ProfessorRequestForm(forms.ModelForm[ProfessorRequest]):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["title"].widget.attrs["autofocus"] = True

    class Meta:
        model = ProfessorRequest
        fields = ("title", "message")
        labels: ClassVar[dict[str, Promise]] = {
            "title": _("Title and department"),
            "message": _("How can we verify you?"),
        }
        help_texts: ClassVar[dict[str, Promise]] = {
            "title": _("e.g. Lecturer, Department of Informatics"),
            "message": _(
                "The courses you teach, and a link to a staff page listing you if there is one."
            ),
        }
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "message": forms.Textarea(attrs={"rows": 4}),
        }


class ReviewForm(forms.Form):
    decision = forms.ChoiceField(choices=[("approve", "approve"), ("reject", "reject")])
    courses = forms.ModelMultipleChoiceField(
        queryset=Course.objects.none(), required=False, label=_("Courses they teach")
    )
    note = forms.CharField(
        max_length=500, required=False, label=_("Note to the user (when rejecting)")
    )

    def __init__(self, *args: Any, candidate: User, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        courses = self.fields["courses"]
        if isinstance(courses, forms.ModelMultipleChoiceField):
            courses.queryset = Course.objects.filter(university=candidate.university)
