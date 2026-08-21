"""
"تحلیل داشبورد‌ها با هوش مصنوعی" (section 5) — sends the dashboard's
underlying STRUCTURED query results (never a screenshot) to the runtime LLM
and asks for a ~5-line plain-Persian summary a sales manager can act on.
"""
import json

from django.db.models import Avg, Count

from apps.intelligence.client import complete_and_log
from apps.rules_engine.models import DecisionRecord, RuleRun

SYSTEM_PROMPT = """شما تحلیلگر داده برای یک مدیر فروش B2B هستید. داده‌های ساختاریافته زیر خروجی واقعی
موتور تصمیم است. یک خلاصه حداکثر ۵ خطی، به فارسی ساده و غیرفنی بنویسید که مهم‌ترین الگو یا ریسک را
برای یک مدیر فروش (نه تحلیلگر داده) برجسته کند. هیچ عددی را که در داده نیامده حدس نزنید."""


def _latest_run_stats(organization):
    latest_run = RuleRun.objects.filter(organization=organization, status=RuleRun.Status.SUCCEEDED).order_by("-finished_at").first()
    if latest_run is None:
        return None
    decisions = DecisionRecord.objects.filter(run=latest_run)
    category_counts = list(decisions.values("category").annotate(count=Count("id")).order_by("-count"))
    flagged_count = decisions.filter(is_low_confidence=True).count()
    return {
        "run_id": str(latest_run.id),
        "customers_processed": latest_run.customers_processed,
        "category_counts": category_counts,
        "low_confidence_customers": flagged_count,
        "finished_at": str(latest_run.finished_at),
    }


def generate_dashboard_analysis(*, organization, dashboard) -> str:
    stats = _latest_run_stats(organization)
    if stats is None:
        return "هنوز هیچ اجرای موفق موتور تصمیمی برای این سازمان وجود ندارد."

    user_prompt = f"داده‌های ساختاریافته داشبورد «{dashboard.name}»:\n{json.dumps(stats, ensure_ascii=False, indent=2)}"
    result = complete_and_log(
        [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_prompt}],
        organization=organization, purpose="dashboard_analysis",
        related_object_type="dashboard", related_object_id=dashboard.id, max_tokens=500,
    )
    return result.text
