from django.contrib import admin
from django.urls import path

from core import api, views

urlpatterns = [
    path("", views.page),
    path("healthz", views.healthz),
    path("robots.txt", views.robots),
    path("files/<int:pk>/", views.document),
    path("api/upload", api.upload),
    path("api/<path:name>", api.dispatch),
    path("manage/", admin.site.urls),
]
