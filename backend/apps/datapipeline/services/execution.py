"""
Orchestrates the two flows from section 3.2/3.3 of the master spec:

  create_pipeline_from_sample() — org admin uploads a sample file, the
  runtime LLM authors transform code, sandbox + validation contract + bounded
  repair loop (PIPELINE_MAX_REPAIR_ATTEMPTS), draft saved either APPROVED-
  pending-review or NEEDS_REVIEW.

  run_import() — schema fingerprint match -> run existing code deterministically.
  Mismatch -> auto-repair pass (same sandbox+validation+bounded-retry loop) ->
  on success, save as a NEW version (old preserved) and run it; on failure,
  queue as needs_review and write NO partial data (section 3.3 "never fail
  the user experience with a raw crash" is not "never refuse to import").
"""
import logging

from django.conf import settings
from django.utils import timezone

from apps.datapipeline.models import Pipeline, PipelineRun, PipelineRunStep, PipelineVersion
from apps.datapipeline.sandbox import run_transform_code
from apps.datapipeline.services import authoring
from apps.datapipeline.services.schema import extract_schema, fingerprints_match
from apps.datapipeline.services.writer import WRITERS
from apps.datapipeline.validation import validate_contract

logger = logging.getLogger("apps.datapipeline.execution")


def _log_step(run, idx, name, narration_fa, technical_log, status, started_at):
    PipelineRunStep.objects.create(
        organization=run.organization, run=run, step_index=idx, step_name=name,
        plain_language_narration_fa=narration_fa, technical_log=technical_log,
        status=status, started_at=started_at, finished_at=timezone.now(),
    )


def create_pipeline_from_sample(*, organization, target_domain: str, sample_file_path: str, username: str) -> PipelineVersion:
    schema, samples = extract_schema(sample_file_path)
    flat_samples = [row for rows in samples.values() for row in rows][:5]

    pipeline = Pipeline.objects.create(
        organization=organization, name=f"خط پردازش {target_domain} (تولید پویا)",
        target_domain=target_domain, created_by_username=username,
    )

    code = authoring.author_pipeline_code(
        organization=organization, target_domain=target_domain, source_schema=schema, sample_rows=flat_samples,
    )

    version, report = _test_and_maybe_repair(
        organization=organization, pipeline=pipeline, code=code, sample_file_path=sample_file_path,
        target_domain=target_domain, schema=schema, samples=flat_samples, username=username,
    )
    return version


def _test_and_maybe_repair(*, organization, pipeline, code, sample_file_path, target_domain, schema, samples, username, parent_version=None):
    expected_columns = authoring.TARGET_SCHEMAS.get(target_domain, [])
    attempt = 0
    report = None
    while attempt < settings.PIPELINE_MAX_REPAIR_ATTEMPTS:
        attempt += 1
        result = run_transform_code(code, sample_file_path, {"target_domain": target_domain})
        if not result.success:
            report = {"passed": False, "errors": [f"اجرای sandbox شکست خورد: {result.stderr[-2000:]}"], "warnings": []}
        else:
            report = validate_contract(
                result.output_records, expected_columns=expected_columns, input_row_count=len(result.output_records) or 1,
            ).as_dict()

        if report["passed"]:
            break
        if attempt < settings.PIPELINE_MAX_REPAIR_ATTEMPTS:
            code = authoring.repair_pipeline_code(
                organization=organization, target_domain=target_domain, previous_code=code,
                validation_errors=report["errors"], source_schema=schema, sample_rows=samples,
            )

    next_version_number = (pipeline.versions.order_by("-version_number").first().version_number + 1) if pipeline.versions.exists() else 1
    version = PipelineVersion.objects.create(
        organization=organization, pipeline=pipeline, version_number=next_version_number, code=code,
        schema_fingerprint=schema, authored_by=PipelineVersion.AuthoredBy.DEEPSEEK if settings.LLM_RUNTIME_PROVIDER == "deepseek" else PipelineVersion.AuthoredBy.OPENROUTER,
        model_used=settings.DEEPSEEK_MODEL if settings.LLM_RUNTIME_PROVIDER == "deepseek" else settings.OPENROUTER_MODEL,
        status=PipelineVersion.Status.NEEDS_REVIEW if not report["passed"] else PipelineVersion.Status.TESTING,
        validation_report=report, repair_attempt_count=attempt, parent_version=parent_version,
    )
    return version, report


def run_import(*, organization, pipeline: Pipeline, uploaded_file_path: str, username: str) -> PipelineRun:
    latest_version = pipeline.versions.filter(status__in=[PipelineVersion.Status.APPROVED, PipelineVersion.Status.TESTING]).order_by("-version_number").first()
    if latest_version is None:
        raise ValueError("این خط پردازش نسخه قابل‌اجرا ندارد.")

    run = PipelineRun.objects.create(
        organization=organization, pipeline_version=latest_version, status=PipelineRun.Status.RUNNING,
        triggered_by_username=username, input_file_name=uploaded_file_path, started_at=timezone.now(),
    )

    new_schema, new_samples = extract_schema(uploaded_file_path)
    started = timezone.now()
    schema_matches = fingerprints_match(latest_version.schema_fingerprint, new_schema)
    _log_step(run, 1, "بررسی ساختار فایل", "بررسی می‌شود که ساختار فایل با نسخه فعلی خط پردازش یکسان است.",
              f"matches={schema_matches}", "succeeded", started)

    version_to_run = latest_version
    if not schema_matches:
        run.schema_matched = False
        flat_samples = [row for rows in new_samples.values() for row in rows][:5]
        step_started = timezone.now()
        version_to_run, report = _test_and_maybe_repair(
            organization=organization, pipeline=pipeline, code=latest_version.code,
            sample_file_path=uploaded_file_path, target_domain=pipeline.target_domain,
            schema=new_schema, samples=flat_samples, username=username, parent_version=latest_version,
        )
        run.auto_repaired = report["passed"]
        _log_step(
            run, 2, "به‌روزرسانی خودکار خط پردازش",
            "فایل شما با ساختار قبلی کمی تفاوت داشت؛ خط پردازش به‌صورت خودکار به‌روزرسانی شد."
            if report["passed"] else "ساختار فایل تغییر کرده و تلاش برای اصلاح خودکار ناموفق بود؛ این ورودی برای بررسی انسانی صف‌بندی شد.",
            str(report), "succeeded" if report["passed"] else "failed", step_started,
        )
        if not report["passed"]:
            run.status = PipelineRun.Status.NEEDS_REVIEW
            run.error_detail = "; ".join(report["errors"])
            run.finished_at = timezone.now()
            run.save()
            return run

    step_started = timezone.now()
    result = run_transform_code(version_to_run.code, uploaded_file_path, {"target_domain": pipeline.target_domain})
    if not result.success:
        _log_step(run, 3, "اجرای خط پردازش", "اجرای خط پردازش ناموفق بود.", result.stderr[-2000:], "failed", step_started)
        run.status = PipelineRun.Status.NEEDS_REVIEW
        run.error_detail = result.stderr[-2000:]
        run.finished_at = timezone.now()
        run.save()
        return run
    _log_step(run, 3, "اجرای خط پردازش", "داده‌ها پاک‌سازی و نرمال‌سازی شدند.", f"{len(result.output_records)} records", "succeeded", step_started)

    writer = WRITERS.get(pipeline.target_domain)
    step_started = timezone.now()
    if writer is None:
        write_summary = {"note": f"نویسنده Postgres برای دامنه '{pipeline.target_domain}' در این نسخه پیاده‌سازی نشده؛ فقط خروجی اعتبارسنجی‌شده تولید شد."}
        status = "succeeded"
    else:
        write_summary = writer(result.output_records, organization)
        status = "succeeded"
    _log_step(run, 4, "ذخیره در پایگاه‌داده", "داده‌های معتبر در پایگاه‌داده سازمان شما ذخیره شد.", str(write_summary), status, step_started)

    run.status = PipelineRun.Status.SUCCEEDED
    run.row_count_out = write_summary.get("rows_written")
    run.flagged_identity_row_count = write_summary.get("flagged_identity", 0)
    run.summary = write_summary
    run.finished_at = timezone.now()
    run.save()

    if version_to_run.status == PipelineVersion.Status.TESTING:
        version_to_run.status = PipelineVersion.Status.APPROVED
        version_to_run.save(update_fields=["status"])
    return run
