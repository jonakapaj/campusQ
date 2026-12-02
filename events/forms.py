from datetime import timedelta
from typing import Any, ClassVar

from django import forms
from django.utils import timezone
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from events.models import Event


class DateTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(format="%Y-%m-%dT%H:%M", **kwargs)


class EventForm(forms.ModelForm[Event]):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["title"].widget.attrs["autofocus"] = True

    class Meta:
        model = Event
        fields = ("title", "association", "starts_at", "ends_at", "location", "description")
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "starts_at": DateTimeInput(),
            "ends_at": DateTimeInput(),
            "description": forms.Textarea(attrs={"rows": 4}),
        }
        help_texts: ClassVar[dict[str, Promise]] = {
            "association": _("e.g. the Informatics Students' Club"),
            "location": _("e.g. Hall 101, Faculty of Natural Sciences"),
        }

    def clean_starts_at(self) -> Any:
        starts = self.cleaned_data["starts_at"]
        now = timezone.now()
        if starts < now:
            raise forms.ValidationError(_("The event must be in the future."))
        if starts > now + timedelta(days=365):
            raise forms.ValidationError(_("Events can be at most a year ahead."))
        return starts

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        starts, ends = data.get("starts_at"), data.get("ends_at")
        if starts and ends and ends <= starts:
            self.add_error("ends_at", _("The end must be after the start."))
        return data
