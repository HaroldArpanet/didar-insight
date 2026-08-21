from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from apps.core.viewsets import OrgScopedModelViewSet
from apps.tenancy.permissions import IsOrgMember

from .models import Dashboard, DashboardAIAnalysis
from .serializers import DashboardAIAnalysisSerializer, DashboardSerializer
from .services import generate_dashboard_analysis


class DashboardViewSet(OrgScopedModelViewSet):
    queryset = Dashboard.objects.all()
    serializer_class = DashboardSerializer

    @action(detail=True, methods=["post"], url_path="analyze")
    def analyze(self, request, pk=None):
        dashboard = self.get_object()
        summary = generate_dashboard_analysis(organization=request.user.organization, dashboard=dashboard)
        analysis = DashboardAIAnalysis.objects.create(
            organization=dashboard.organization, dashboard=dashboard, summary_fa=summary,
        )
        return Response(DashboardAIAnalysisSerializer(analysis).data)


@api_view(["POST"])
@permission_classes([IsOrgMember])
def quick_analysis(request):
    """
    "تحلیل داشبورد‌ها با هوش مصنوعی" for the results-browser page, which has
    no pre-built Superset dashboard to attach to — lazily creates (once) a
    default Dashboard row scoped to the org's latest rule-engine output so
    the AI analysis endpoint has somewhere to log its result.
    """
    org = request.user.organization
    dashboard, _ = Dashboard.objects.get_or_create(
        organization=org, name="خلاصه نتایج موتور تصمیم", defaults={"definition": {}},
    )
    summary = generate_dashboard_analysis(organization=org, dashboard=dashboard)
    analysis = DashboardAIAnalysis.objects.create(organization=org, dashboard=dashboard, summary_fa=summary)
    return Response(DashboardAIAnalysisSerializer(analysis).data)
