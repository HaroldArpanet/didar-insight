from django.db import models

from apps.core.models import TenantScopedModel


class LLMCallLog(TenantScopedModel):
    """
    Every LLM call in the platform (pipeline/rule authoring+repair, decision
    explanations, dashboard analysis, assistant chat) logs here for the
    demo's cost narrative: "here's what this costs to run per customer."
    """

    class Provider(models.TextChoices):
        ANTHROPIC = "anthropic", "Anthropic (Claude)"
        DEEPSEEK = "deepseek", "DeepSeek"
        OPENROUTER = "openrouter", "OpenRouter"

    class Purpose(models.TextChoices):
        PIPELINE_AUTHORING = "pipeline_authoring", "نویسندگی خط پردازش"
        PIPELINE_REPAIR = "pipeline_repair", "ترمیم خط پردازش"
        RULE_AUTHORING = "rule_authoring", "نویسندگی قانون"
        DECISION_EXPLANATION = "decision_explanation", "توضیح تصمیم"
        DASHBOARD_ANALYSIS = "dashboard_analysis", "تحلیل داشبورد"
        ASSISTANT_CHAT = "assistant_chat", "گفتگوی دستیار"
        PIPELINE_STEP_NARRATION = "pipeline_step_narration", "روایت مرحله خط پردازش"

    provider = models.CharField(max_length=20, choices=Provider.choices)
    model = models.CharField(max_length=64)
    purpose = models.CharField(max_length=32, choices=Purpose.choices)
    prompt_tokens = models.IntegerField(default=0)
    completion_tokens = models.IntegerField(default=0)
    total_tokens = models.IntegerField(default=0)
    estimated_cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=0)
    latency_ms = models.IntegerField(null=True, blank=True)
    success = models.BooleanField(default=True)
    error_detail = models.TextField(blank=True)
    related_object_type = models.CharField(max_length=50, blank=True)
    related_object_id = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = "intelligence_llmcalllog"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "purpose", "-created_at"])]
