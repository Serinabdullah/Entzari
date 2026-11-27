from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("staff/", include("staff.urls")),
    path("timetable/", include("timetable.urls")),
    path("import/", include("timetable.import_urls")),
    path("", include("core.urls")),
]
