from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.tenancy.permissions import IsOrgMember

from .models import DecisionRecord, RuleRun, RuleRunNodeLog, RuleSet, RuleSetVersion
from .serializers import (
    DecisionRecordSerializer,
    RuleRunNodeLogSerializer,
    RuleRunSerializer,
    RuleSetSerializer,
    RuleSetVersionSerializer,
)


class RuleSetViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RuleSetSerializer
    permission_classes = [IsOrgMember]

    def get_queryset(self):
        return RuleSet.objects.filter(organization_id=self.request.user.organization_id)


class RuleSetVersionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RuleSetVersionSerializer
    permission_classes = [IsOrgMember]
    filterset_fields = ["rule_set", "status"]

    def get_queryset(self):
        return RuleSetVersion.objects.filter(organization_id=self.request.user.organization_id)


class RuleRunViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RuleRunSerializer
    permission_classes = [IsOrgMember]
    filterset_fields = ["status", "rule_set_version"]

    def get_queryset(self):
        return RuleRun.objects.filter(organization_id=self.request.user.organization_id).select_related("rule_set_version__rule_set")

    @action(detail=True, methods=["get"])
    def node_logs(self, request, pk=None):
        run = self.get_object()
        customer_id = request.query_params.get("customer")
        qs = RuleRunNodeLog.objects.filter(run=run)
        if customer_id:
            qs = qs.filter(customer_id=customer_id)
        return Response(RuleRunNodeLogSerializer(qs.order_by("started_at"), many=True).data)


class DecisionRecordViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DecisionRecordSerializer
    permission_classes = [IsOrgMember]
    filterset_fields = ["run", "category", "customer"]

    def get_queryset(self):
        qs = DecisionRecord.objects.filter(organization_id=self.request.user.organization_id).select_related("customer")
        search = self.request.query_params.get("search")
        if search:
            qs = qs.filter(customer__source_id__icontains=search)
        latest_only = self.request.query_params.get("latest_run_only")
        if latest_only == "1" and not self.request.query_params.get("run"):
            latest_run = RuleRun.objects.filter(
                organization_id=self.request.user.organization_id, status=RuleRun.Status.SUCCEEDED
            ).order_by("-finished_at").first()
            if latest_run:
                qs = qs.filter(run=latest_run)
        return qs.order_by("-created_at")

    @action(detail=True, methods=["get"])
    def trace(self, request, pk=None):
        decision = self.get_object()
        logs = RuleRunNodeLog.objects.filter(run=decision.run, customer=decision.customer).order_by("started_at")
        return Response({
            "decision": DecisionRecordSerializer(decision).data,
            "node_logs": RuleRunNodeLogSerializer(logs, many=True).data,
        })
