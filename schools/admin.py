from django.contrib import admin

from .models import School


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "is_active"]

    def has_delete_permission(self, request, obj=None):
        return False  # records are never deleted; use is_active
