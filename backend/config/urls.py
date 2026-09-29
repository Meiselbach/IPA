from django.urls import path, re_path

from ipa.api import api
from ipa.core import views

urlpatterns = [
    path("healthz", views.healthz, name="healthz"),
    path("readyz", views.readyz, name="readyz"),
    path("api/v1/", api.urls),
    # Everything else is a client-side route of the React SPA (when a build is configured).
    # Asset-like paths (with a file extension) never fall back to index.html: a missing
    # bundle must be a clean 404, not HTML served as JavaScript.
    re_path(r"^(?!api/|static/|assets/)(?!.*\.[A-Za-z0-9]{1,8}$).*$", views.spa_index, name="spa"),
]
