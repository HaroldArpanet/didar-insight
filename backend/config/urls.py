from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/tenancy/", include("apps.tenancy.urls")),
    path("api/datapipeline/", include("apps.datapipeline.urls")),
    path("api/rules-engine/", include("apps.rules_engine.urls")),
    path("api/analytics/", include("apps.analytics.urls")),
    path("api/assistant/", include("apps.assistant.urls")),
    path("api/integrations/", include("apps.integrations_stub.urls")),
]
