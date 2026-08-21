"""
Pipeline authoring/execution metadata. A Pipeline groups immutable, versioned
PipelineVersions (generated Python transform code, never re-interpreted by an
LLM at run time — see docs/architecture/datapipeline.md and section 3.1 of
the master spec). Each import produces one PipelineRun with a JSONB step
trace (PipelineRunStep) so "why did this row come out this way" is always
answerable from stored data, not recomputed.
"""
import uuid

from django.db import models

from apps.core.models import TenantScopedModel


class Pipeline(TenantScopedModel):
    class TargetDomain(models.TextChoices):
        CUSTOMERS = "customers", "مشتریان"
        PRODUCTS = "products", "محصولات"
        INVOICES = "invoices", "فاکتورها"
        SALES = "sales", "فروش"
        COST_COMPONENTS = "cost_components", "اجزای هزینه تحقق"
        COLLECTIONS = "collections", "وصول"
        COMPLAINTS = "complaints", "شکایات"
        COMPLAINT_LINKS = "complaint_links", "اتصال شکایت"
        CRM_INTERACTIONS = "crm_interactions", "تعاملات CRM"
        DEVELOPMENT_REQUESTS = "development_requests", "درخواست توسعه"
        LOT_QUALITY = "lot_quality", "کیفیت لات"
        HEMBAFT_LOT = "hembaft_lot", "همبافت لات"
        OFFERS = "offers", "آفرها"
        WALLET_SHARE = "wallet_share", "سهم سبد"
        MARKET_SIGNAL = "market_signal", "سیگنال بازار"
        MONTHLY_COST_ESTIMATE = "monthly_cost_estimate", "برآورد هزینه ماهانه"

    name = models.CharField(max_length=200)
    target_domain = models.CharField(max_length=32, choices=TargetDomain.choices)
    created_by_username = models.CharField(max_length=150, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "datapipeline_pipeline"
        indexes = [models.Index(fields=["organization", "target_domain"])]

    def __str__(self):
        return f"{self.name} ({self.target_domain})"


class PipelineVersion(TenantScopedModel):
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

    pipeline = models.ForeignKey(Pipeline, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    code = models.TextField(help_text="Generated pandas/stdlib transform code. Pure, no network/filesystem beyond the sandbox contract.")
    schema_fingerprint = models.JSONField(default=dict, help_text="Sheet/column/dtype signature this version expects on input.")
    prompt_used = models.TextField(blank=True)
    model_used = models.CharField(max_length=64, blank=True)
    authored_by = models.CharField(max_length=20, choices=AuthoredBy.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    validation_report = models.JSONField(default=dict, blank=True)
    repair_attempt_count = models.PositiveIntegerField(default=0)
    parent_version = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="derived_versions"
    )
    approved_by_username = models.CharField(max_length=150, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "datapipeline_pipelineversion"
        constraints = [
            models.UniqueConstraint(fields=["pipeline", "version_number"], name="uniq_pipeline_version_number")
        ]
        ordering = ["-version_number"]

    def __str__(self):
        return f"{self.pipeline.name} v{self.version_number} ({self.status})"


class PipelineRun(TenantScopedModel):
    class Status(models.TextChoices):
        QUEUED = "queued", "در صف"
        RUNNING = "running", "در حال اجرا"
        SUCCEEDED = "succeeded", "موفق"
        FAILED = "failed", "ناموفق"
        NEEDS_REVIEW = "needs_review", "نیاز به بررسی"

    pipeline_version = models.ForeignKey(PipelineVersion, on_delete=models.PROTECT, related_name="runs")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    triggered_by_username = models.CharField(max_length=150, blank=True)
    input_file_name = models.CharField(max_length=255, blank=True)
    schema_matched = models.BooleanField(default=True)
    auto_repaired = models.BooleanField(default=False)
    row_count_in = models.IntegerField(null=True, blank=True)
    row_count_out = models.IntegerField(null=True, blank=True)
    flagged_identity_row_count = models.IntegerField(default=0)
    summary = models.JSONField(default=dict, blank=True)
    error_detail = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "datapipeline_pipelinerun"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "status"])]


class PipelineRunStep(TenantScopedModel):
    run = models.ForeignKey(PipelineRun, on_delete=models.CASCADE, related_name="steps")
    step_index = models.PositiveIntegerField()
    step_name = models.CharField(max_length=200)
    plain_language_narration_fa = models.TextField(
        blank=True, help_text="Persian, non-technical narration shown by default in the monitoring panel."
    )
    technical_log = models.TextField(blank=True, help_text="Raw log, shown behind 'نمایش جزئیات فنی'.")
    status = models.CharField(max_length=20, default="running")
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "datapipeline_pipelinerunstep"
        ordering = ["run", "step_index"]
        constraints = [
            models.UniqueConstraint(fields=["run", "step_index"], name="uniq_run_step_index")
        ]
