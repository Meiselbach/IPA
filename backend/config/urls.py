from django.urls import path, re_path

from ipa.api import api
from ipa.core import views

urlpatterns = [
    path("healthz", views.healthz, name="healthz"),
    path("readyz", views.readyz, name="readyz"),
    path("api/v1/", api.urls),
    # Everything else is a client-side route of the React SPA (when a build is configured).
    re_path(r"^(?!api/|static/).*$", views.spa_index, name="spa"),
]
