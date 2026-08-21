"""
"موتور تصمیم" (Decision Engine) — deliberately named distinct from "پایپلاین"
(pipeline) in the Persian UI so the two concepts stay conceptually separate:
a pipeline cleans data, the decision engine turns clean data into a decision.
See docs/architecture/rules_engine.md for the naming rationale.

A RuleSetVersion's `graph_definition` is a directed graph of nodes:
  input        -> binds to one or more Pipeline outputs
  calculation  -> deterministic Python (generated once, tested, versioned,
                  then run as plain code forever after — never re-interpreted
                  by an LLM at execution time, same pattern as pipelines)
  decision     -> the ONLY node type allowed to call an LLM at run time, and
                  only to explain numbers already computed upstream, never to
                  produce a number itself
  output       -> writes the final DecisionRecord

Execution is per-customer; every node's input/output is logged to
RuleRunNodeLog so "why did this account get this recommendation" is always a
stored, inspectable answer (section 4.3 of the master spec).
"""
from django.db import models

from apps.core.models import TenantScopedModel


class RuleSet(TenantScopedModel):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    created_by_username = models.CharField(max_length=150, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "rules_engine_ruleset"

    def __str__(self):
        return self.name


class RuleSetVersion(TenantScopedModel):
    class AuthoredBy(models.TextChoices):
        CLAUDE_REFERENCE = "claude_reference", "Claude (مرجع)"
        DEEPSEEK = "deepseek", "DeepSeek"
        OPENROUTER = "openrouter", "OpenRouter"
        HUMAN = "human", "دستی"

    class Status(models.TextChoices):
        DRAFT = "draft", "پیش‌نویس"
        TESTING = "testing", "در حال آزمایش"
        NEEDS_REVIEW = "needs_review", "نیاز به بررسی"
        APPROVED = "approved", "تأیید شده"
        REJECTED = "rejected", "رد شده"

    rule_set = models.ForeignKey(RuleSet, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    graph_definition = models.JSONField(
        default=dict, help_text="{'nodes': [...], 'edges': [...]} — see docs/architecture/rules_engine.md"
    )
    calculation_node_code = models.JSONField(
        default=dict, help_text="node_id -> generated Python source for that calculation node."
    )
    prompt_used = models.TextField(blank=True)
    model_used = models.CharField(max_length=64, blank=True)
    authored_by = models.CharField(max_length=20, choices=AuthoredBy.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    validation_report = models.JSONField(default=dict, blank=True)
    parent_version = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="derived_versions"
    )
    approved_by_username = models.CharField(max_length=150, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rules_engine_rulesetversion"
        constraints = [
            models.UniqueConstraint(fields=["rule_set", "version_number"], name="uniq_ruleset_version_number")
        ]
        ordering = ["-version_number"]


class RuleRun(TenantScopedModel):
    class Status(models.TextChoices):
        QUEUED = "queued", "در صف"
        RUNNING = "running", "در حال اجرا"
        SUCCEEDED = "succeeded", "موفق"
        FAILED = "failed", "ناموفق"

    rule_set_version = models.ForeignKey(RuleSetVersion, on_delete=models.PROTECT, related_name="runs")
    pipeline_runs = models.ManyToManyField(
        "datapipeline.PipelineRun",
        related_name="rule_runs",
        help_text="Which pipeline output(s) this run consumed — a rule set may bind multiple pipelines.",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    triggered_by_username = models.CharField(max_length=150, blank=True)
    customers_total = models.IntegerField(default=0)
    customers_processed = models.IntegerField(default=0)
    summary = models.JSONField(default=dict, blank=True)
    error_detail = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rules_engine_rulerun"
        ordering = ["-created_at"]


class DecisionCategory(models.TextChoices):
    GROW = "GROW", "رشد"
    PROTECT = "PROTECT", "حفاظت"
    FIX = "FIX", "اصلاح"
    REDUCE = "REDUCE", "کاهش"


class DecisionRecord(TenantScopedModel):
    run = models.ForeignKey(RuleRun, on_delete=models.CASCADE, related_name="decisions")
    customer = models.ForeignKey("datapipeline.Customer", on_delete=models.PROTECT, related_name="decisions")
    category = models.CharField(max_length=16, choices=DecisionCategory.choices)
    scores = models.JSONField(
        default=dict, help_text="RFM, real margin, wallet headroom, complaint severity — every computed input to the category."
    )
    recommendation_fa = models.TextField(blank=True)
    explanation_fa = models.TextField(blank=True)
    reasoning_trace = models.JSONField(
        default=list, help_text="Step-by-step: what data the decision node looked at, what it concluded, why."
    )
    evidence_refs = models.JSONField(default=dict, blank=True)
    is_low_confidence = models.BooleanField(
        default=False, help_text="True when the customer has an unresolved identity flag (see Customer.is_flagged_identity)."
    )

    class Meta:
        db_table = "rules_engine_decisionrecord"
        indexes = [
            models.Index(fields=["organization", "run"]),
            models.Index(fields=["organization", "customer"]),
            models.Index(fields=["organization", "category"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["run", "customer"], name="uniq_decision_run_customer")
        ]


class RuleRunNodeLog(TenantScopedModel):
    run = models.ForeignKey(RuleRun, on_delete=models.CASCADE, related_name="node_logs")
    customer = models.ForeignKey(
        "datapipeline.Customer", on_delete=models.CASCADE, related_name="+", null=True, blank=True
    )
    node_id = models.CharField(max_length=100)
    node_type = models.CharField(max_length=20)
    input_snapshot = models.JSONField(default=dict, blank=True)
    output_snapshot = models.JSONField(default=dict, blank=True)
    llm_prompt = models.TextField(blank=True)
    llm_response = models.TextField(blank=True)
    status = models.CharField(max_length=20, default="succeeded")
    error_detail = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "rules_engine_rulerunnodelog"
        indexes = [
            models.Index(fields=["organization", "run", "node_id"]),
            models.Index(fields=["organization", "run", "customer"]),
        ]
