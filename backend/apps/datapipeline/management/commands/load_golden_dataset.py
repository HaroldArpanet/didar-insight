"""
Loads DATASET.xlsx into the reference organization using the golden,
Claude-authored pipeline (apps.datapipeline.golden.load), and records the
run as a normal Pipeline/PipelineVersion/PipelineRun/PipelineRunStep so the
monitoring page and demo have real, inspectable run history — not just a
side-loaded fixture.
"""
import time
from datetime import timezone as dt_timezone

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.core.rls import set_session_org_context
from apps.datapipeline.golden.load import load_all
from apps.datapipeline.models import Pipeline, PipelineRun, PipelineRunStep, PipelineVersion
from apps.tenancy.models import Organization

SHEET_STEPS = [
    ("مشتریان", "customers", "بارگذاری و پاک‌سازی مشتریان — شناسایی رکوردهای مبهم هویت"),
    ("محصولات", "products", "بارگذاری مستر محصول"),
    ("فاکتورها", "invoices", "بارگذاری هدر فاکتورها و اتصال به مشتری"),
    ("همبافت_لات", "hembaft_lots", "بارگذاری نگاشت همبافت به لات تولید"),
    ("فروش", "sales_lines", "بارگذاری خطوط فروش و اتصال به فاکتور، مشتری، محصول"),
    ("اجزای_هزینه_تحقق", "cost_components", "بارگذاری هزینه تحقق‌یافته (مبنای realized)"),
    ("برآورد_هزینه_ماهانه", "monthly_cost_estimates", "بارگذاری برآورد هزینه ماهانه (مبنای estimated)"),
    ("وصول", "collections", "بارگذاری رویدادهای وصول و اتصال به فاکتور"),
    ("شکایات", "complaints", "بارگذاری شکایات"),
    ("اتصال_شکایت", "complaint_links", "اتصال شکایات به خطوط فروش"),
    ("تعاملات_CRM", "crm_interactions", "بارگذاری تعاملات CRM — فقط آخرین نسخه هر رکورد"),
    ("درخواست_توسعه", "development_requests", "بارگذاری درخواست‌های توسعه محصول"),
    ("کیفیت_لات", "lot_quality", "بارگذاری اندازه‌گیری‌های کیفیت آزمایشگاه"),
    ("آفرها", "offers", "بارگذاری پیشنهادهای تجاری"),
    ("سهم_سبد", "wallet_share", "بارگذاری برآورد سهم از سبد مشتری"),
    ("سیگنال_بازار", "market_signals", "بارگذاری سیگنال‌های بازار"),
]


class Command(BaseCommand):
    help = "Load DATASET.xlsx into the reference organization via the golden pipeline."

    def add_arguments(self, parser):
        parser.add_argument("--file", default="/data/DATASET.xlsx")
        parser.add_argument("--org-slug", default="nafis-nakh-reference")

    def handle(self, *args, **options):
        try:
            organization = Organization.objects.get(slug=options["org_slug"])
        except Organization.DoesNotExist as exc:
            raise CommandError(
                f"Organization '{options['org_slug']}' not found — run `seed_reference_org` first."
            ) from exc

        set_session_org_context(organization.id)

        if PipelineRun.objects.filter(organization=organization, status=PipelineRun.Status.SUCCEEDED).exists():
            self.stdout.write(self.style.WARNING("Golden dataset already loaded for this org — skipping (idempotent)."))
            return

        pipeline, _ = Pipeline.objects.get_or_create(
            organization=organization,
            name="خط پردازش مرجع — DATASET.xlsx",
            target_domain=Pipeline.TargetDomain.CUSTOMERS,
            defaults={"created_by_username": "system"},
        )
        version = PipelineVersion.objects.create(
            organization=organization,
            pipeline=pipeline,
            version_number=1,
            code="apps/datapipeline/golden/load.py (hand-authored reference implementation)",
            schema_fingerprint={"sheets": [s[0] for s in SHEET_STEPS], "source": "DATASET.xlsx / METADATA.xlsx"},
            prompt_used=(
                "Reference implementation authored directly (not via a live API call) using the full "
                "DATASET.xlsx + METADATA.xlsx schema, relationships, integration rules, and data-quality "
                "notes as the specification. See docs/architecture/intelligence.md."
            ),
            model_used="claude-sonnet-4-5 (session-authored)",
            authored_by=PipelineVersion.AuthoredBy.CLAUDE_REFERENCE,
            status=PipelineVersion.Status.APPROVED,
            approved_by_username="system",
            approved_at=timezone.now(),
        )
        run = PipelineRun.objects.create(
            organization=organization,
            pipeline_version=version,
            status=PipelineRun.Status.RUNNING,
            triggered_by_username="system",
            input_file_name=options["file"],
            started_at=timezone.now(),
        )

        import pandas as pd

        xl = pd.ExcelFile(options["file"])
        total_in, total_out, flagged = 0, 0, 0
        step_records = []
        failure = None

        try:
            # Everything the sheet loop writes (domain rows + step logs) is one
            # transaction: a failure partway through must not leave partially
            # loaded reference-org data sitting in Postgres (learned the hard
            # way — see docs/architecture/datapipeline.md "known limitations").
            with transaction.atomic():
                for idx, (sheet, key, narration_fa) in enumerate(SHEET_STEPS, start=1):
                    step_started = time.monotonic()
                    started_at = timezone.now()
                    self.stdout.write(f"  [{idx}/{len(SHEET_STEPS)}] {sheet} ...")

                    from apps.datapipeline.golden import load as golden

                    fn = getattr(golden, f"load_{key}")
                    result = fn(xl, organization)

                    duration_ms = int((time.monotonic() - step_started) * 1000)
                    total_in += result.get("rows_in", 0)
                    total_out += result.get("rows_out", 0)
                    flagged += result.get("flagged_identity", 0)
                    step_records.append(dict(
                        step_index=idx, step_name=sheet, plain_language_narration_fa=narration_fa,
                        technical_log=repr(result), status="succeeded",
                        started_at=started_at, finished_at=timezone.now(), duration_ms=duration_ms,
                    ))
                    self.stdout.write(self.style.SUCCESS(f"      {result}"))
        except Exception as exc:  # noqa: BLE001 - deliberately broad: any failure must roll back and be recorded
            failure = (sheet, exc)

        if failure:
            sheet, exc = failure
            PipelineRunStep.objects.create(
                organization=organization, run=run, step_index=1, step_name=sheet,
                plain_language_narration_fa=f"خطا در بارگذاری {sheet}: {exc}",
                technical_log=repr(exc), status="failed", started_at=timezone.now(), finished_at=timezone.now(),
            )
            run.status = PipelineRun.Status.FAILED
            run.error_detail = f"{sheet}: {exc}"
            run.finished_at = timezone.now()
            run.save()
            raise CommandError(f"Golden load failed at sheet {sheet}: {exc}") from exc

        for rec in step_records:
            PipelineRunStep.objects.create(organization=organization, run=run, **rec)

        run.status = PipelineRun.Status.SUCCEEDED
        run.row_count_in = total_in
        run.row_count_out = total_out
        run.flagged_identity_row_count = flagged
        run.finished_at = timezone.now()
        run.summary = {"sheets": len(SHEET_STEPS), "rows_in": total_in, "rows_out": total_out, "flagged_identity_customers": flagged}
        run.save()
        self.stdout.write(self.style.SUCCESS(f"Golden dataset loaded: {total_out} rows across {len(SHEET_STEPS)} sheets, {flagged} flagged-identity customers."))
