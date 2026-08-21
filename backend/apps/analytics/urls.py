from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import DashboardViewSet, quick_analysis

router = DefaultRouter()
router.register("dashboards", DashboardViewSet, basename="dashboard")

app_name = "analytics"
urlpatterns = [path("quick-analysis/", quick_analysis, name="quick-analysis")] + router.urls
