from django.conf import settings
from django.urls import path
from django.views.static import serve

from sport import views

urlpatterns = [
    path("", views.home),
    path("api/<str:action>", views.api),
    path("export/<str:kind>", views.download),
    path("static/<path:path>", serve, {"document_root": settings.BASE_DIR / "static"}),
]
