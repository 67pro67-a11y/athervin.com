from django.contrib.admin import AdminSite
from django.http import HttpResponseRedirect


class SettingsSite(AdminSite):
    """The settings pages use the website's own login (password plus emailed code), never a separate one."""
    site_header = "Athervin settings"
    site_title = "Athervin settings"
    index_title = "Prices, services, staff, due dates and firm details"
    site_url = "/#staff"

    def has_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def login(self, request, extra_context=None):
        return HttpResponseRedirect("/#admin")
