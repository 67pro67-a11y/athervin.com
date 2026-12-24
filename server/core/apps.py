from django.apps import AppConfig
from django.contrib.admin.apps import AdminConfig


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = "Website settings"


class SettingsAdminConfig(AdminConfig):
    default_site = "core.site.SettingsSite"
