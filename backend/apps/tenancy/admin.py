from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Organization, User


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "is_reference_org", "created_at"]


@admin.register(User)
class DidarUserAdmin(UserAdmin):
    list_display = ["username", "email", "role", "organization", "is_active"]
    fieldsets = UserAdmin.fieldsets + (("Didar Insight", {"fields": ("organization", "role")}),)
