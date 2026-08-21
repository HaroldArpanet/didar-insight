import json

from apps.intelligence.client import LLMProxyUnavailable, complete_and_log

from .tools import TOOL_IMPLEMENTATIONS, TOOL_SCHEMAS

SYSTEM_PROMPT = """شما دستیار داخلی پلتفرم هوش تجاری حساب‌های B2B هستید. فقط بر اساس داده‌های واقعی سازمان
که از طریق ابزارها دریافت می‌کنید پاسخ دهید — هرگز عددی را حدس نزنید. پاسخ را به فارسی ساده و غیرفنی،
برای یک مدیر فروش بنویسید. اگر ابزار مناسبی برای پاسخ به سوال وجود ندارد، صادقانه بگویید که نمی‌دانید.
شما فقط می‌توانید توضیح دهید، جستجو کنید و پیشنهاد دهید — نمی‌توانید پایپلاین، قانون یا داده‌ای را تغییر دهید.
پاسخ را به‌صورت متن ساده بنویسید — از Markdown (مثل ** یا #) استفاده نکنید، چون در پنل نمایش داده نمی‌شود."""

MAX_TOOL_ITERATIONS = 4


def run_chat_turn(*, organization, history: list[dict], user_message: str) -> dict:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history, {"role": "user", "content": user_message}]
    tool_trace = []

    for _ in range(MAX_TOOL_ITERATIONS):
        try:
            result = complete_and_log(
                messages, organization=organization, purpose="assistant_chat", tools=TOOL_SCHEMAS, max_tokens=800,
            )
        except LLMProxyUnavailable:
            return {"reply": "در حال حاضر دستیار هوشمند در دسترس نیست (اتصال به سرویس هوش مصنوعی برقرار نشد).", "tool_trace": tool_trace}

        if not result.tool_calls:
            return {"reply": result.text, "tool_trace": tool_trace}

        messages.append({"role": "assistant", "content": result.text or "", "tool_calls": result.tool_calls})
        for call in result.tool_calls:
            fn_name = call["function"]["name"]
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            impl = TOOL_IMPLEMENTATIONS.get(fn_name)
            output = impl(organization, **args) if impl else {"error": f"unknown tool {fn_name}"}
            tool_trace.append({"tool": fn_name, "args": args, "output": output})
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(output, ensure_ascii=False, default=str)})

    return {"reply": "پاسخ کامل در دسترس نبود — لطفاً سوال را ساده‌تر بپرسید.", "tool_trace": tool_trace}
