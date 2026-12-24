from django.contrib import admin, messages

from . import models as m
from .api import invite
from .duedates import refresh_tasks
from .notices import announce


class Logged(admin.ModelAdmin):
    """Every change made in Settings also goes to the change log."""
    def note(self, request, what, obj, detail=""):
        m.AuditLog.objects.create(who=f"{request.user.name} <{request.user.email}>", action=what, detail=detail,
                                  target=f"{obj._meta.verbose_name}: {obj}"[:200], ip=request.META.get("HTTP_X_REAL_IP") or None)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        self.note(request, "Settings changed" if change else "Settings added", obj, ", ".join(form.changed_data))

    def delete_model(self, request, obj):
        self.note(request, "Settings deleted", obj)
        super().delete_model(request, obj)


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(m.Firm)
class FirmAdmin(Logged):
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(m.User)
class UserAdmin(Logged):
    list_display = ["name", "email", "role", "code", "title", "client", "is_active", "last_login"]
    list_filter = ["role", "is_active"]
    search_fields = ["name", "email"]
    fields = ["name", "email", "role", "code", "title", "membership", "client", "is_active", "locked_until"]
    actions = ["send_link"]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.set_unusable_password()
        super().save_model(request, obj, form, change)
        if not change:
            invite(obj)
            messages.info(request, f"A link to set the password was emailed to {obj.email}.")

    def has_delete_permission(self, request, obj=None):
        return False  # turn "Can log in" off instead, so past work keeps its name

    @admin.action(description="Email a link to set a new password")
    def send_link(self, request, users):
        for u in users:
            invite(u, new=not u.has_usable_password())
        messages.info(request, "Sent.")


class PlanInline(admin.StackedInline):
    model = m.Plan
    extra = 0


@admin.register(m.Service)
class ServiceAdmin(Logged):
    list_display = ["name", "group", "price", "per", "active"]
    list_editable = ["price", "active"]
    list_filter = ["group", "active"]
    search_fields = ["name"]
    inlines = [PlanInline]


@admin.register(m.ServiceGroup)
class GroupAdmin(Logged):
    list_display = ["name", "expert", "order"]


@admin.register(m.Expert)
class ExpertAdmin(Logged):
    list_display = ["name", "emails"]


@admin.register(m.Holiday)
class HolidayAdmin(Logged):
    list_display = ["date", "name"]


@admin.register(m.NoticeSource)
class SourceAdmin(Logged):
    list_display = ["name", "url", "active", "last_ok", "last_error"]


@admin.register(m.Extension)
class ExtensionAdmin(Logged):
    list_display = ["filing", "old_due", "new_due", "states", "source", "active"]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        moved = refresh_tasks(obj.filing, obj.old_due)
        if obj.active and not change:
            announce(obj, moved)


@admin.register(m.Notice)
class NoticeAdmin(ReadOnly):
    list_display = ["seen", "source", "title", "result"]


@admin.register(m.Client)
class ClientAdmin(Logged):
    list_display = ["name", "code", "entity", "gstin", "manager"]
    search_fields = ["name", "pan", "gstin"]

    def has_add_permission(self, request):
        return False  # added from the Clients page, which checks PAN and GSTIN

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(m.Email)
class EmailAdmin(ReadOnly):
    list_display = ["created", "to", "subject", "status", "error"]
    list_filter = ["status"]
    fields = ["to", "subject", "body", "status", "tries", "error", "created", "sent"]

    def get_queryset(self, request):  # codes and password links are not shown to anyone
        return super().get_queryset(request).filter(secret=False).defer("attachment")


@admin.register(m.AuditLog)
class AuditAdmin(ReadOnly):
    list_display = ["at", "who", "action", "target", "detail"]
    search_fields = ["who", "target", "action"]
    list_filter = ["action"]
