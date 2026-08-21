"""
The decision/LLM node (section 4.2) — the ONLY node type allowed to call an
LLM at run time, and only to explain numbers already computed by the
deterministic calculation nodes upstream. It is never asked to produce a
number itself; the category (GROW/PROTECT/FIX/REDUCE) and every score are
fixed before this function is even called. If the LLM call fails, a
deterministic Persian fallback explanation is used instead — the customer
still gets a correct, evidence-backed category and reasoning trace even
when DeepSeek/OpenRouter is unreachable, decoupling correctness from
explanation quality.
"""
import json
import logging

from apps.intelligence.client import LLMProxyUnavailable, complete_and_log

logger = logging.getLogger("apps.rules_engine.decision_llm")

SYSTEM_PROMPT = """شما دستیار توضیح تصمیم برای یک پلتفرم هوش تجاری B2B هستید. اعداد و دسته‌بندی از قبل توسط
کد قطعی محاسبه شده‌اند — شما هرگز نباید عددی محاسبه یا حدس بزنید یا دسته‌بندی را تغییر دهید. فقط باید همین
اعداد را به زبان فارسیِ ساده و غیرفنی، برای یک مدیر فروش (نه یک تحلیلگر داده)، توضیح دهید و یک اقدام
پیشنهادی مشخص بدهید. خروجی را دقیقاً به‌صورت JSON با این ساختار برگردانید:
{"explanation": "توضیح ۲ تا ۳ جمله‌ای", "recommendation": "یک اقدام پیشنهادی مشخص و عملی",
 "reasoning_trace": [{"step": "نام مرحله", "detail": "توضیح کوتاه"}]}"""


def _fallback(category: str, reasons: list[str]) -> dict:
    return {
        "explanation": " ".join(reasons) if reasons else f"این مشتری در دسته {category} قرار گرفت.",
        "recommendation": {
            "GROW": "ظرفیت رشد این مشتری را با پیشنهاد تجاری هدفمند دنبال کنید.",
            "PROTECT": "رابطه فعلی را با پیگیری منظم حفظ کنید؛ ریسک از دست دادن این حساب را پایین نگه دارید.",
            "FIX": "قبل از هر اقدام تجاری جدید، مشکل حاشیه سود یا شکایات این مشتری را بررسی و اصلاح کنید.",
            "REDUCE": "سرمایه‌گذاری تجاری روی این حساب را کاهش دهید؛ اولویت با حساب‌های دیگر است.",
        }.get(category, ""),
        "reasoning_trace": [{"step": "قانون تصمیم", "detail": r} for r in reasons],
        "generated_by": "fallback_template",
    }


def explain_decision(*, organization, customer_source_id: str, category: str, reasons: list[str], scores: dict) -> dict:
    user_prompt = f"""شناسه مشتری: {customer_source_id}
دسته‌بندی محاسبه‌شده (قطعی، غیرقابل‌تغییر): {category}
دلایل قانون تصمیم: {reasons}
اعداد محاسبه‌شده:
{json.dumps(scores, ensure_ascii=False, indent=2)}"""

    try:
        result = complete_and_log(
            [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_prompt}],
            organization=organization, purpose="decision_explanation",
            related_object_type="customer", related_object_id=customer_source_id,
            response_format_json=True, max_tokens=700,
        )
        parsed = json.loads(result.text)
        parsed["generated_by"] = f"{result.provider}:{result.model}"
        return parsed
    except (LLMProxyUnavailable, Exception) as exc:  # noqa: BLE001 - deliberate broad fallback
        logger.warning("[decision_llm] falling back to template explanation for %s: %s", customer_source_id, exc)
        return _fallback(category, reasons)
