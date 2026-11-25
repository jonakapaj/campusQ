from django.contrib import admin

from moderation.models import Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin[Report]):
    list_display = ("__str__", "reporter", "status", "handled_by", "created_at")
    list_filter = ("status", "reason")
    list_select_related = ("reporter", "handled_by")
    raw_id_fields = ("reporter", "post", "comment", "answer", "handled_by")
