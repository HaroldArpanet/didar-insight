from rest_framework.routers import DefaultRouter

from .views import PipelineRunViewSet, PipelineVersionViewSet, PipelineViewSet

router = DefaultRouter()
router.register("pipelines", PipelineViewSet, basename="pipeline")
router.register("versions", PipelineVersionViewSet, basename="pipeline-version")
router.register("runs", PipelineRunViewSet, basename="pipeline-run")

app_name = "datapipeline"
urlpatterns = router.urls
