from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Teacher, AuditEvent


@admin.register(Teacher)
class TeacherAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("ExaTest", {"fields": ("verified",)}),)


@admin.register(AuditEvent)
class AuditAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "resource")
    readonly_fields = ("created_at", "actor", "action", "resource")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
