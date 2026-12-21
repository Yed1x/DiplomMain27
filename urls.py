from django.conf import settings
from django.urls import path
from django.views.static import serve

from sport import views
from sport.calendar_export import export_calendar
from sport.experiments import study_download

urlpatterns = [
    path("schedule.ics", export_calendar),
    path("studies/<int:pk>/<str:kind>", study_download),
    path("", views.home),
    path("api/<str:action>", views.api),
    path("export/<str:kind>", views.download),
    path("static/<path:path>", serve, {"document_root": settings.BASE_DIR / "static"}),
]
