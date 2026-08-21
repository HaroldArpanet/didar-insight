"""
Per-customer graph executor for the golden rule set. Walks: input -> four
calculation nodes -> categorize -> decision/LLM node -> output, logging
every node's input/output to RuleRunNodeLog (section 4.3) so a manager or a
judge can always ask "why did this account get this recommendation" and get
a stored, inspectable answer.

Dynamic (non-golden) rule sets follow the same shape but calculation node
code comes from RuleSetVersion.calculation_node_code (LLM-authored) instead
of this module — see docs/architecture/rules_engine.md "known limitations"
for what's implemented of that path in this build.
"""
import logging

from django.utils import timezone

from apps.datapipeline.models import Customer
from apps.rules_engine.golden.calculations import RuleContext, calc_complaint_severity, calc_real_margin, calc_rfm, calc_wallet_headroom
from apps.rules_engine.golden.categorize import categorize
from apps.rules_engine.models import DecisionRecord, RuleRun, RuleRunNodeLog
from apps.rules_engine.services.decision_llm import explain_decision

logger = logging.getLogger("apps.rules_engine.engine")

NODE_SEQUENCE = ["calc_rfm", "calc_real_margin", "calc_wallet_headroom", "calc_complaint_severity", "categorize", "decision_explain"]


def _log_node(run, customer_id, node_id, node_type, input_snapshot, output_snapshot, started, llm_prompt="", llm_response=""):
    finished = timezone.now()
    RuleRunNodeLog.objects.create(
        organization=run.organization, run=run, customer_id=customer_id, node_id=node_id, node_type=node_type,
        input_snapshot=input_snapshot, output_snapshot=output_snapshot, llm_prompt=llm_prompt, llm_response=llm_response,
        started_at=started, finished_at=finished, duration_ms=int((finished - started).total_seconds() * 1000),
    )


def run_golden_rule_set(*, run: RuleRun, limit: int | None = None, skip_llm: bool = False):
    organization = run.organization
    ctx = RuleContext.build(organization.id)

    customers = Customer.objects.filter(organization=organization).order_by("source_id")
    if limit:
        customers = customers[:limit]
    customers = list(customers)

    run.customers_total = len(customers)
    run.status = RuleRun.Status.RUNNING
    run.started_at = timezone.now()
    run.save(update_fields=["customers_total", "status", "started_at"])

    processed = 0
    category_counts = {"GROW": 0, "PROTECT": 0, "FIX": 0, "REDUCE": 0}
    for customer in customers:
        cid = str(customer.id)
        started = timezone.now()

        rfm = calc_rfm(cid, ctx)
        _log_node(run, customer.id, "calc_rfm", "calculation", {"customer_id": customer.source_id}, rfm, started)

        started = timezone.now()
        margin = calc_real_margin(cid, ctx)
        _log_node(run, customer.id, "calc_real_margin", "calculation", {"customer_id": customer.source_id}, margin, started)

        started = timezone.now()
        wallet = calc_wallet_headroom(cid, ctx)
        _log_node(run, customer.id, "calc_wallet_headroom", "calculation", {"customer_id": customer.source_id}, wallet, started)

        started = timezone.now()
        complaints = calc_complaint_severity(cid, ctx)
        _log_node(run, customer.id, "calc_complaint_severity", "calculation", {"customer_id": customer.source_id}, complaints, started)

        started = timezone.now()
        cat_result = categorize(rfm, margin, wallet, complaints)
        _log_node(run, customer.id, "categorize", "calculation", {"rfm": rfm, "margin": margin, "wallet": wallet, "complaints": complaints}, cat_result, started)

        scores = {"rfm": rfm, "real_margin": margin, "wallet_headroom": wallet, "complaint_severity": complaints}
        started = timezone.now()
        if skip_llm:
            from apps.rules_engine.services.decision_llm import _fallback

            explanation = _fallback(cat_result["category"], cat_result["reasons"])
        else:
            explanation = explain_decision(
                organization=organization, customer_source_id=customer.source_id,
                category=cat_result["category"], reasons=cat_result["reasons"], scores=scores,
            )
        _log_node(
            run, customer.id, "decision_explain", "decision", {"category": cat_result["category"], "scores": scores}, explanation, started,
            llm_prompt="see apps.rules_engine.services.decision_llm.SYSTEM_PROMPT", llm_response=explanation.get("explanation", ""),
        )

        DecisionRecord.objects.update_or_create(
            run=run, customer=customer,
            defaults=dict(
                organization=organization,
                category=cat_result["category"],
                scores=scores,
                recommendation_fa=explanation.get("recommendation", ""),
                explanation_fa=explanation.get("explanation", ""),
                reasoning_trace=explanation.get("reasoning_trace", []),
                evidence_refs={"reasons": cat_result["reasons"]},
                is_low_confidence=customer.is_flagged_identity,
            ),
        )
        category_counts[cat_result["category"]] += 1
        processed += 1
        if processed % 50 == 0:
            run.customers_processed = processed
            run.save(update_fields=["customers_processed"])

    run.customers_processed = processed
    run.status = RuleRun.Status.SUCCEEDED
    run.finished_at = timezone.now()
    run.summary = {"category_counts": category_counts, "customers_processed": processed}
    run.save()
    return run
