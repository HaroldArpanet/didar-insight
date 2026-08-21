"""
Tool implementations for the assistant's tool-calling loop (section 7).
Every tool calls the SAME Django services/querysets the rest of the panel
uses — no business logic is duplicated here, only read access, and every
tool is implicitly org-scoped (RLS + explicit organization filter).
"""
from apps.datapipeline.models import Customer, PipelineRun
from apps.rules_engine.models import DecisionRecord, RuleRun

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "search_customers",
            "description": "جستجوی مشتریان سازمان بر اساس بخشی از شناسه مشتری.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "بخشی از Customer_ID"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_decision_trace",
            "description": "دریافت آخرین تصمیم و توضیح آن (چرا این مشتری در این دسته قرار گرفت) برای یک مشتری مشخص.",
            "parameters": {
                "type": "object",
                "properties": {"customer_source_id": {"type": "string"}},
                "required": ["customer_source_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_pipeline_status",
            "description": "وضعیت آخرین اجراهای خط پردازش داده سازمان.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "count_customers_by_category",
            "description": "تعداد مشتریان در هر دسته (GROW/PROTECT/FIX/REDUCE) در آخرین اجرای موتور تصمیم.",
            "parameters": {
                "type": "object",
                "properties": {"category": {"type": "string", "enum": ["GROW", "PROTECT", "FIX", "REDUCE"]}},
            },
        },
    },
]


def search_customers(organization, query: str):
    customers = Customer.objects.filter(organization=organization, source_id__icontains=query)[:10]
    return [
        {"source_id": c.source_id, "segment": c.customer_segment, "is_flagged_identity": c.is_flagged_identity}
        for c in customers
    ]


def get_decision_trace(organization, customer_source_id: str):
    decision = (
        DecisionRecord.objects.filter(organization=organization, customer__source_id=customer_source_id)
        .order_by("-created_at").first()
    )
    if not decision:
        return {"found": False}
    return {
        "found": True,
        "category": decision.category,
        "explanation": decision.explanation_fa,
        "recommendation": decision.recommendation_fa,
        "is_low_confidence": decision.is_low_confidence,
        "scores": decision.scores,
    }


def get_pipeline_status(organization):
    runs = PipelineRun.objects.filter(organization=organization).order_by("-created_at")[:5]
    return [
        {"pipeline": r.pipeline_version.pipeline.name, "status": r.status, "rows_out": r.row_count_out, "created_at": str(r.created_at)}
        for r in runs
    ]


def count_customers_by_category(organization, category: str | None = None):
    latest_run = RuleRun.objects.filter(organization=organization, status=RuleRun.Status.SUCCEEDED).order_by("-finished_at").first()
    if not latest_run:
        return {"found": False}
    qs = DecisionRecord.objects.filter(run=latest_run)
    if category:
        return {"category": category, "count": qs.filter(category=category).count()}
    from django.db.models import Count

    return {"counts": list(qs.values("category").annotate(count=Count("id")))}


TOOL_IMPLEMENTATIONS = {
    "search_customers": search_customers,
    "get_decision_trace": get_decision_trace,
    "get_pipeline_status": get_pipeline_status,
    "count_customers_by_category": count_customers_by_category,
}
