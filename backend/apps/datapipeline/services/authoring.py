"""
Dynamic pipeline authoring — the runtime LLM provider (DeepSeek by default,
OpenRouter as an alternate) writes the transform code for every organization
other than the golden reference org. See docs/architecture/intelligence.md
and section 3.2 of the master spec.

Only sends schema + a small row sample to the LLM, never a full dataset
(token/cost discipline, section 6).
"""
from apps.intelligence.client import complete_and_log

SYSTEM_PROMPT = """شما یک مهندس داده هستید که کد پایتون (فقط pandas و کتابخانه استاندارد) برای پاک‌سازی
و نرمال‌سازی یک فایل اکسل منبع به یک اسکیمای هدف مشخص می‌نویسید. قوانین اجباری زیر را رعایت کنید:

1. فقط یک تابع با امضای `def transform(xl: pandas.ExcelFile) -> pandas.DataFrame` بنویسید.
2. فقط از pandas، numpy، datetime، re، math، decimal، json، jdatetime استفاده کنید — هیچ import دیگری، هیچ
   دسترسی به شبکه یا فایل‌سیستم مجاز نیست.
3. فروش و وصول هرگز مستقیماً روی شماره فاکتور join نشوند — هر دو باید از طریق جدول فاکتورها متصل شوند.
4. ستون Available_At باید در خروجی حفظ شود — رکورد فقط از آن تاریخ به بعد معتبر است.
5. اگر دو مبنای هزینه (تحقق‌یافته/برآوردی) وجود دارد، هرگز آن‌ها را بدون یک ستون basis مشخص با هم ترکیب نکنید.
6. برای تعاملات CRM با چند Record_Version، فقط آخرین نسخه هر Interaction_ID را نگه دارید.
7. اگر شناسه مشتری را نمی‌توانید با اطمینان به مشتر ی موجود متصل کنید، آن را حدس نزنید — رکورد را
   به همان شکل با تمام ستون‌های موردنیاز اسکیمای هدف برگردانید تا لایه بعدی آن را علامت‌گذاری کند.
8. خروجی باید دقیقاً ستون‌های اسکیمای هدف را داشته باشد (نام و ترتیب مهم نیست، فقط حضور آن‌ها).

فقط کد پایتون را برگردانید — بدون توضیح، بدون Markdown fencing."""

TARGET_SCHEMAS = {
    "customers": [
        "source_id", "location_id", "customer_segment", "relationship_start_date",
        "credit_limit", "payment_terms_days", "customer_status", "source_system", "sales_rep_id",
    ],
}


def build_authoring_prompt(*, target_domain: str, source_schema: dict, sample_rows: list[dict], business_context: str = "") -> list[dict]:
    target_columns = TARGET_SCHEMAS.get(target_domain, [])
    user_prompt = f"""دامنه هدف: {target_domain}
ستون‌های اسکیمای هدف که باید در DataFrame خروجی وجود داشته باشند: {target_columns}

اسکیمای فایل منبع (نام شیت‌ها/ستون‌ها/انواع داده):
{source_schema}

نمونه ردیف‌ها (حداکثر چند ردیف، نه کل فایل):
{sample_rows[:5]}

زمینه کسب‌وکار: {business_context or "پلتفرم هوش تجاری حساب‌های B2B — نساجی/نخ"}

تابع transform را طبق قوانین سیستم بنویسید."""
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_prompt}]


def author_pipeline_code(*, organization, target_domain: str, source_schema: dict, sample_rows: list[dict]) -> str:
    messages = build_authoring_prompt(target_domain=target_domain, source_schema=source_schema, sample_rows=sample_rows)
    result = complete_and_log(
        messages, organization=organization, purpose="pipeline_authoring",
        related_object_type="pipeline", related_object_id=target_domain,
    )
    return _strip_markdown_fence(result.text)


def repair_pipeline_code(*, organization, target_domain: str, previous_code: str, validation_errors: list[str], source_schema: dict, sample_rows: list[dict]) -> str:
    messages = build_authoring_prompt(target_domain=target_domain, source_schema=source_schema, sample_rows=sample_rows)
    messages.append({"role": "assistant", "content": previous_code})
    messages.append({
        "role": "user",
        "content": "کد بالا این خطاهای اعتبارسنجی را دارد، لطفاً آن را اصلاح کنید و کل تابع transform را دوباره کامل برگردانید:\n"
        + "\n".join(f"- {e}" for e in validation_errors),
    })
    result = complete_and_log(
        messages, organization=organization, purpose="pipeline_repair",
        related_object_type="pipeline", related_object_id=target_domain,
    )
    return _strip_markdown_fence(result.text)


def _strip_markdown_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines)
    return text
