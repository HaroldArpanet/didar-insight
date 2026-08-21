import uuid
from pathlib import Path

from django.conf import settings
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.core.viewsets import OrgScopedModelViewSet
from apps.tenancy.permissions import IsOrgAdmin, IsOrgMember

from .models import Pipeline, PipelineRun, PipelineVersion
from .serializers import (
    PipelineRunSerializer,
    PipelineSerializer,
    PipelineVersionDetailSerializer,
    PipelineVersionSerializer,
)
from .tasks import create_pipeline_from_sample_task, run_import_task


def _save_upload(uploaded_file) -> str:
    upload_dir = Path(settings.MEDIA_ROOT) / "pipeline_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = upload_dir / f"{uuid.uuid4()}_{uploaded_file.name}"
    with open(dest, "wb") as f:
        for chunk in uploaded_file.chunks():
            f.write(chunk)
    return str(dest)


class PipelineViewSet(OrgScopedModelViewSet):
    """
    Pipelines are only ever created through `create_from_sample` (the LLM-
    authoring flow) — never via a raw POST. `PipelineSerializer` marks every
    field read-only for exactly this reason: it makes the generic
    ModelViewSet `create`/`update`/`destroy` actions unusable rather than
    silently accepting empty/invalid rows from any authenticated org_user.
    Explicitly disabling those HTTP verbs here documents that intent instead
    of relying on the serializer shape alone.
    """

    queryset = Pipeline.objects.all()
    serializer_class = PipelineSerializer
    parser_classes = [MultiPartParser, FormParser]
    http_method_names = ["get", "post", "head", "options"]  # POST only for @action routes below

    def create(self, request, *args, **kwargs):
        raise MethodNotAllowed("POST", detail="پایپلاین فقط از طریق «ساخت خط پردازش جدید» ایجاد می‌شود.")

    def get_permissions(self):
        if self.action in ("create_from_sample", "import_file"):
            return [IsOrgAdmin()]
        return [IsOrgMember()]

    @action(detail=False, methods=["post"], url_path="create-from-sample")
    def create_from_sample(self, request):
        target_domain = request.data.get("target_domain")
        sample_file = request.FILES.get("file")
        if not target_domain or not sample_file:
            return Response({"detail": "target_domain و file الزامی هستند."}, status=400)
        path = _save_upload(sample_file)
        task = create_pipeline_from_sample_task.delay(
            str(request.user.organization_id), target_domain, path, request.user.username,
        )
        return Response({"task_id": task.id, "detail": "ساخت خط پردازش در پس‌زمینه آغاز شد."}, status=202)

    @action(detail=True, methods=["post"], url_path="import")
    def import_file(self, request, pk=None):
        pipeline = self.get_object()
        uploaded_file = request.FILES.get("file")
        if not uploaded_file:
            return Response({"detail": "file الزامی است."}, status=400)
        path = _save_upload(uploaded_file)
        task = run_import_task.delay(
            str(request.user.organization_id), str(pipeline.id), path, request.user.username,
        )
        return Response({"task_id": task.id, "detail": "وارد کردن فایل در پس‌زمینه آغاز شد."}, status=202)


class PipelineVersionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PipelineVersion.objects.all()
    permission_classes = [IsOrgMember]
    filterset_fields = ["pipeline", "status"]

    def get_queryset(self):
        return PipelineVersion.objects.filter(organization_id=self.request.user.organization_id)

    def get_serializer_class(self):
        return PipelineVersionDetailSerializer if self.action == "retrieve" else PipelineVersionSerializer

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        if request.user.role != "org_admin":
            raise PermissionDenied("فقط مدیر سازمان می‌تواند نسخه را تأیید کند.")
        from django.utils import timezone

        from apps.core.audit import log_action

        version = self.get_object()
        version.status = PipelineVersion.Status.APPROVED
        version.approved_by_username = request.user.username
        version.approved_at = timezone.now()
        version.save(update_fields=["status", "approved_by_username", "approved_at"])
        log_action(
            request=request, action="pipeline_version.approve", organization_id=version.organization_id,
            object_type="PipelineVersion", object_id=version.id,
        )
        return Response(PipelineVersionDetailSerializer(version).data)


class PipelineRunViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PipelineRun.objects.all()
    serializer_class = PipelineRunSerializer
    permission_classes = [IsOrgMember]
    filterset_fields = ["status", "pipeline_version"]

    def get_queryset(self):
        return PipelineRun.objects.filter(organization_id=self.request.user.organization_id).select_related("pipeline_version__pipeline").prefetch_related("steps")
