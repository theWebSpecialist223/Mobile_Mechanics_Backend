from django.contrib import admin
from .models import Mechanic, MechanicApplication


@admin.register(Mechanic)
class MechanicAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "rating", "is_available", "created_at")
    list_filter = ("is_available", "created_at")
    search_fields = ("user__username", "user__email", "user__phone_number")


@admin.register(MechanicApplication)
class MechanicApplicationAdmin(admin.ModelAdmin):
    list_display = ("id", "applicant", "full_legal_name", "status", "years_experience", "service_area", "submitted_at")
    list_filter = ("status", "has_own_tools", "submitted_at")
    search_fields = ("applicant__username", "full_legal_name", "service_area")
