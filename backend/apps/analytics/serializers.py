from rest_framework import serializers

from .models import Dashboard, DashboardAIAnalysis


class DashboardAIAnalysisSerializer(serializers.ModelSerializer):
    class Meta:
        model = DashboardAIAnalysis
        fields = ["id", "dashboard", "summary_fa", "created_at"]
        read_only_fields = fields


class DashboardSerializer(serializers.ModelSerializer):
    latest_analysis = serializers.SerializerMethodField()

    class Meta:
        model = Dashboard
        fields = ["id", "name", "rule_set_version", "superset_dashboard_id", "definition", "is_active", "created_at", "latest_analysis"]
        read_only_fields = ["id", "created_at", "latest_analysis"]

    def get_latest_analysis(self, obj):
        a = obj.ai_analyses.order_by("-created_at").first()
        return DashboardAIAnalysisSerializer(a).data if a else None
