from typing import ClassVar

from django import forms
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from moderation.models import Report


class ReportForm(forms.ModelForm[Report]):
    class Meta:
        model = Report
        fields = ("reason", "details")
        labels: ClassVar[dict[str, Promise]] = {
            "reason": _("What's wrong?"),
            "details": _("Anything else we should know? (optional)"),
        }
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "reason": forms.RadioSelect(),
            "details": forms.Textarea(attrs={"rows": 3}),
        }
