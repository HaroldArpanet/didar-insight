"""
Native results browser is the primary, always-demoable surface (section 5 of
the master spec: "Do not let a Superset integration issue block the rest of
the platform from being demoable"). It reads apps.rules_engine.DecisionRecord
directly — no separate model needed for the browser itself. Dashboard here
is the thin link into Superset (an enhancement layer on top), plus the
stored AI-generated dashboard summary.
"""
from django.db import models

from apps.core.models import TenantScopedModel


class Dashboard(TenantScopedModel):
    name = models.CharField(max_length=200)
    rule_set_version = models.ForeignKey(
        "rules_engine.RuleSetVersion", on_delete=models.SET_NULL, null=True, blank=True, related_name="dashboards"
    )
    superset_dashboard_id = models.CharField(max_length=64, blank=True)
    definition = models.JSONField(default=dict, blank=True, help_text="LLM-proposed chart/grouping definition.")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "analytics_dashboard"

    def __str__(self):
        return self.name


class DashboardAIAnalysis(TenantScopedModel):
    dashboard = models.ForeignKey(Dashboard, on_delete=models.CASCADE, related_name="ai_analyses")
    summary_fa = models.TextField(blank=True)
    underlying_query_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "analytics_dashboardaianalysis"
        ordering = ["-created_at"]
