"""
The validation contract a sandbox-executed pipeline's output must pass
before it is trusted (section 3.2 step 5). If it fails, the caller feeds
this report back to the LLM for a bounded repair loop (see services/
authoring.py); if still failing after PIPELINE_MAX_REPAIR_ATTEMPTS, the
pipeline draft is marked needs_review rather than silently accepted.
"""
from dataclasses import dataclass, field


@dataclass
class ValidationReport:
    passed: bool
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def as_dict(self):
        return {"passed": self.passed, "errors": self.errors, "warnings": self.warnings}


def validate_contract(
    records: list[dict],
    *,
    expected_columns: list[str],
    input_row_count: int,
    max_null_rate: float = 0.05,
    min_output_ratio: float = 0.5,
    max_output_ratio: float = 1.5,
) -> ValidationReport:
    errors, warnings = [], []

    if not records:
        errors.append("خروجی خالی است — هیچ ردیفی تولید نشد.")
        return ValidationReport(passed=False, errors=errors, warnings=warnings)

    present_columns = set(records[0].keys())
    missing = [c for c in expected_columns if c not in present_columns]
    if missing:
        errors.append(f"ستون‌های موردانتظار وجود ندارند: {missing}")

    for col in expected_columns:
        if col not in present_columns:
            continue
        nulls = sum(1 for r in records if r.get(col) in (None, ""))
        rate = nulls / len(records)
        if rate > max_null_rate:
            warnings.append(f"نرخ خالی‌بودن ستون '{col}' غیرعادی است: {rate:.1%}")

    ratio = len(records) / max(input_row_count, 1)
    if not (min_output_ratio <= ratio <= max_output_ratio):
        errors.append(
            f"نسبت ردیف‌های خروجی به ورودی غیرمنطقی است ({ratio:.2f}) — "
            f"ورودی {input_row_count}، خروجی {len(records)}."
        )

    return ValidationReport(passed=not errors, errors=errors, warnings=warnings)
