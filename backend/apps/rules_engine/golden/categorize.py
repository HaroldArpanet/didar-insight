"""
GROW / PROTECT / FIX / REDUCE categorization — the golden rule set's final
calculation node, combining the outputs of every upstream calculation node.
Deterministic decision tree, not ML: every branch is a named, explainable
threshold so the decision/LLM node (and a human in Q&A) can point at exactly
which numbers drove the category.
"""

HIGH_COMPLAINT_SEVERITY_THRESHOLD = 6
GOOD_MARGIN_PCT = 0.15
LOW_COMPLAINT_SEVERITY_THRESHOLD = 2


def categorize(rfm: dict, margin: dict, wallet: dict, complaints: dict) -> dict:
    reasons = []
    margin_pct = margin["real_margin_pct"]
    severity = complaints["weighted_severity_score"]
    monetary_score = rfm["m_score"]
    headroom = wallet.get("headroom_amount") or 0

    if margin_pct is None:
        # Not enough realized/estimated cost data to compute a defensible margin
        # (cost_coverage_pct < 50%, see calc_real_margin) — route to FIX rather
        # than guess a category off an unreliable or fabricated number.
        return {
            "category": "FIX",
            "reasons": [
                f"داده هزینه کافی برای محاسبه حاشیه سود قابل‌اتکا وجود ندارد "
                f"(پوشش هزینه {margin['cost_coverage_pct']:.0%}) — نیاز به بررسی دستی دارد."
            ],
        }

    if margin_pct < 0 or severity >= HIGH_COMPLAINT_SEVERITY_THRESHOLD:
        if margin_pct < 0:
            reasons.append(f"حاشیه سود واقعی این مشتری منفی است ({margin_pct:.1%}).")
        if severity >= HIGH_COMPLAINT_SEVERITY_THRESHOLD:
            reasons.append(f"امتیاز وزنی شکایات بالاست ({severity}).")
        if monetary_score >= 3:
            category = "FIX"
            reasons.append("با این‌حال حجم خرید مشتری قابل‌توجه است، پس اولویت با اصلاح رابطه است نه کاهش آن.")
        else:
            category = "REDUCE"
            reasons.append("حجم خرید هم پایین است، پس این حساب برای کاهش سرمایه‌گذاری تجاری علامت‌گذاری شد.")
    elif margin_pct >= GOOD_MARGIN_PCT and severity <= LOW_COMPLAINT_SEVERITY_THRESHOLD:
        reasons.append(f"حاشیه سود واقعی خوب است ({margin_pct:.1%}) و شکایات کم است.")
        if headroom > 0:
            category = "GROW"
            reasons.append(f"سهم باقیمانده از سبد خرید مشتری نزد رقبا وجود دارد (حدود {headroom:,.0f} واحد پولی).")
        else:
            category = "PROTECT"
            reasons.append("سهم قابل‌توجهی از سبد خرید مشتری همین حالا نزد ماست؛ اولویت حفظ این جایگاه است.")
    else:
        category = "PROTECT"
        reasons.append(f"حاشیه سود ({margin_pct:.1%}) و سطح شکایات ({severity}) در محدوده متوسط است.")

    return {"category": category, "reasons": reasons}
