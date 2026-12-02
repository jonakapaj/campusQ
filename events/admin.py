from django.contrib import admin

from events.models import Event


@admin.register(Event)
class EventAdmin(admin.ModelAdmin[Event]):
    list_display = ("title", "university", "organizer", "starts_at")
    list_filter = ("university",)
    list_select_related = ("university", "organizer")
    search_fields = ("title", "association", "organizer__email")
    raw_id_fields = ("organizer",)
