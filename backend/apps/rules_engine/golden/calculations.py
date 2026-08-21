"""
Golden, Claude-authored calculation nodes (section 4.2/14 of the master
spec) — deterministic Python, hand-authored/reviewed once, tested against
real DATASET.xlsx data, then run as plain code forever after. No LLM call
happens anywhere in this module; that is the whole point (the workshop
brief's explicit rule against LLM arithmetic — see
docs/architecture/rules_engine.md).

Each `calc_*` function takes a customer_id and a shared `RuleContext`
(pre-fetched, per-run bulk data — never one query per customer) and returns
a small JSON-serializable dict, which becomes part of DecisionRecord.scores
and RuleRunNodeLog.output_snapshot.
"""
import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Sum

from apps.datapipeline.models import (
    Collection,
    Complaint,
    CostComponent,
    Customer,
    Invoice,
    MonthlyCostEstimate,
    SalesLine,
    WalletShare,
)

# Documented business assumption — not derivable from the dataset itself,
# so it must be an explicit, named constant rather than a silent magic
# number. Reasonable placeholder for a high-inflation working-capital cost;
# a real deployment would source this from finance. See
# docs/architecture/rules_engine.md "known limitations".
ANNUAL_COST_OF_MONEY_RATE = Decimal("0.30")

SEVERITY_WEIGHT = {"بحرانی": 4, "زیاد": 3, "متوسط": 2, "کم": 1}


@dataclass
class RuleContext:
    """Bulk-loaded per-run data, shared across all customers being scored —
    avoids N+1 queries when the graph executor walks 600+ customers."""

    organization_id: str
    reference_date: dt.date
    sales_by_customer: dict = field(default_factory=dict)
    invoices_by_customer: dict = field(default_factory=dict)
    cost_by_sales_line: dict = field(default_factory=dict)
    monthly_estimate_by_product_month: dict = field(default_factory=dict)
    collections_by_customer: dict = field(default_factory=dict)
    complaints_by_customer: dict = field(default_factory=dict)
    wallet_share_by_customer: dict = field(default_factory=dict)
    rfm_quantile_cutoffs: dict = field(default_factory=dict)

    @classmethod
    def build(cls, organization_id):
        sales = list(
            SalesLine.objects.filter(organization_id=organization_id).values(
                "id", "customer_id", "product_id", "sale_date", "quantity", "total_amount", "unit_price", "month_code",
            )
        )
        reference_date = max((s["sale_date"] for s in sales if s["sale_date"]), default=dt.date.today())

        sales_by_customer = defaultdict(list)
        for s in sales:
            sales_by_customer[str(s["customer_id"])].append(s)

        invoices_by_customer = defaultdict(list)
        for inv in Invoice.objects.filter(organization_id=organization_id).values("id", "customer_id", "invoice_date"):
            invoices_by_customer[str(inv["customer_id"])].append(inv)

        cost_by_sales_line = {
            str(c["sales_line_id"]): c
            for c in CostComponent.objects.filter(organization_id=organization_id).values("sales_line_id", "unit_cost")
        }
        monthly_estimate = {
            (str(m["product_id"]), m["month_key"]): m["unit_cost_estimate"]
            for m in MonthlyCostEstimate.objects.filter(organization_id=organization_id).values(
                "product_id", "month_key", "unit_cost_estimate"
            )
        }

        collections_by_customer = defaultdict(list)
        for c in Collection.objects.filter(organization_id=organization_id).values("customer_id", "collected_amount", "days_late", "bounced_check"):
            collections_by_customer[str(c["customer_id"])].append(c)

        complaints_by_customer = defaultdict(list)
        for c in Complaint.objects.filter(organization_id=organization_id).values("customer_id", "severity", "status", "reported_at"):
            complaints_by_customer[str(c["customer_id"])].append(c)

        wallet_by_customer = defaultdict(list)
        for w in WalletShare.objects.filter(organization_id=organization_id).order_by("month_key").values(
            "customer_id", "month_key", "estimated_total_purchase", "nafis_purchase"
        ):
            wallet_by_customer[str(w["customer_id"])].append(w)

        ctx = cls(
            organization_id=organization_id, reference_date=reference_date,
            sales_by_customer=sales_by_customer, invoices_by_customer=invoices_by_customer,
            cost_by_sales_line=cost_by_sales_line, monthly_estimate_by_product_month=monthly_estimate,
            collections_by_customer=collections_by_customer, complaints_by_customer=complaints_by_customer,
            wallet_share_by_customer=wallet_by_customer,
        )
        ctx._compute_rfm_quantiles()
        return ctx

    def _compute_rfm_quantiles(self):
        monetary_values, frequency_values, recency_values = [], [], []
        for cust_id, invs in self.invoices_by_customer.items():
            dates = [i["invoice_date"] for i in invs if i["invoice_date"]]
            recency_values.append((self.reference_date - max(dates)).days if dates else 9999)
            frequency_values.append(len(invs))
        for cust_id, lines in self.sales_by_customer.items():
            monetary_values.append(sum((l["total_amount"] or 0) for l in lines))

        def quintiles(values):
            s = sorted(values)
            n = len(s)
            if n == 0:
                return [0, 0, 0, 0]
            return [s[int(n * q)] for q in (0.2, 0.4, 0.6, 0.8)]

        self.rfm_quantile_cutoffs = {
            "monetary": quintiles(monetary_values),
            "frequency": quintiles(frequency_values),
            "recency": quintiles(recency_values),
        }


def _score_from_quintiles(value, cutoffs, higher_is_better=True):
    score = 1
    for cutoff in cutoffs:
        if value > cutoff:
            score += 1
    return score if higher_is_better else (6 - score)


def calc_rfm(customer_id: str, ctx: RuleContext) -> dict:
    invs = ctx.invoices_by_customer.get(customer_id, [])
    lines = ctx.sales_by_customer.get(customer_id, [])
    dates = [i["invoice_date"] for i in invs if i["invoice_date"]]
    recency_days = (ctx.reference_date - max(dates)).days if dates else None
    frequency = len(invs)
    monetary = float(sum((l["total_amount"] or 0) for l in lines))

    r_score = _score_from_quintiles(recency_days if recency_days is not None else 9999, ctx.rfm_quantile_cutoffs["recency"], higher_is_better=False)
    f_score = _score_from_quintiles(frequency, ctx.rfm_quantile_cutoffs["frequency"], higher_is_better=True)
    m_score = _score_from_quintiles(monetary, ctx.rfm_quantile_cutoffs["monetary"], higher_is_better=True)

    return {
        "recency_days": recency_days,
        "frequency_invoices": frequency,
        "monetary_total": monetary,
        "r_score": r_score,
        "f_score": f_score,
        "m_score": m_score,
        "rfm_score": r_score + f_score + m_score,
    }


def calc_real_margin(customer_id: str, ctx: RuleContext) -> dict:
    """
    Cost-of-money-adjusted real margin. Uses realized unit cost
    (CostComponent) where available, falls back to the monthly estimate
    (MonthlyCostEstimate) matched by product+month otherwise — the two
    bases are never blended without a flag (section 3.5). Financing cost
    approximates the carrying cost of capital tied up in receivables using
    ANNUAL_COST_OF_MONEY_RATE and the customer's observed average days-late.
    """
    lines = ctx.sales_by_customer.get(customer_id, [])
    gross_revenue = Decimal("0")
    gross_cost = Decimal("0")
    # Revenue is split into the portion we have a cost basis for (realized or
    # estimated) and the portion we don't. Margin % is computed ONLY over the
    # cost-covered portion — treating unresolved cost as cost=0 would silently
    # manufacture a fake ~100% margin for customers whose lines simply have no
    # matching CostComponent/MonthlyCostEstimate row, which is exactly the
    # "never blend without a basis flag" failure mode section 3.5 warns about.
    cost_covered_revenue = Decimal("0")
    realized_lines, estimated_lines, unresolved_lines = 0, 0, 0

    for line in lines:
        qty = Decimal(str(line["quantity"] or 0))
        revenue = Decimal(str(line["total_amount"] or 0))
        gross_revenue += revenue

        cost_row = ctx.cost_by_sales_line.get(str(line["id"]))
        if cost_row and cost_row["unit_cost"] is not None:
            gross_cost += Decimal(str(cost_row["unit_cost"])) * qty
            cost_covered_revenue += revenue
            realized_lines += 1
        else:
            est = ctx.monthly_estimate_by_product_month.get((str(line["product_id"]), line["month_code"]))
            if est is not None:
                gross_cost += Decimal(str(est)) * qty
                cost_covered_revenue += revenue
                estimated_lines += 1
            else:
                unresolved_lines += 1

    gross_margin = cost_covered_revenue - gross_cost
    cost_coverage_pct = float(cost_covered_revenue / gross_revenue) if gross_revenue else 0.0

    collections = ctx.collections_by_customer.get(customer_id, [])
    days_late_values = [c["days_late"] for c in collections if c["days_late"]]
    avg_days_late = sum(days_late_values) / len(days_late_values) if days_late_values else 0

    # Financing cost is charged against the cost-covered revenue only, for the
    # same reason — we can't defend a financing-cost estimate on revenue we
    # have no cost basis for either.
    financing_cost = cost_covered_revenue * ANNUAL_COST_OF_MONEY_RATE * Decimal(str(avg_days_late)) / Decimal("365")
    real_margin = gross_margin - financing_cost
    margin_reliable = cost_coverage_pct >= 0.5
    real_margin_pct = float(real_margin / cost_covered_revenue) if cost_covered_revenue and margin_reliable else None

    cost_basis = "blended" if (realized_lines and estimated_lines) else ("realized" if realized_lines else "estimated" if estimated_lines else "unresolved")

    return {
        "gross_revenue": float(gross_revenue),
        "cost_covered_revenue": float(cost_covered_revenue),
        "cost_coverage_pct": round(cost_coverage_pct, 4),
        "gross_cost": float(gross_cost),
        "gross_margin": float(gross_margin),
        "avg_days_late": round(avg_days_late, 1),
        "financing_cost": float(financing_cost),
        "real_margin": float(real_margin),
        "real_margin_pct": round(real_margin_pct, 4) if real_margin_pct is not None else None,
        "margin_reliable": margin_reliable,
        "cost_basis": cost_basis,
        "lines_realized_cost": realized_lines,
        "lines_estimated_cost": estimated_lines,
        "lines_unresolved_cost": unresolved_lines,
    }


def calc_wallet_headroom(customer_id: str, ctx: RuleContext) -> dict:
    rows = ctx.wallet_share_by_customer.get(customer_id, [])
    if not rows:
        return {"has_data": False, "wallet_share_pct": None, "headroom_amount": None}
    latest = rows[-1]
    estimated_total = float(latest["estimated_total_purchase"] or 0)
    nafis = float(latest["nafis_purchase"] or 0)
    share_pct = (nafis / estimated_total) if estimated_total else None
    headroom = max(estimated_total - nafis, 0)
    return {
        "has_data": True,
        "month_key": latest["month_key"],
        "estimated_total_purchase": estimated_total,
        "nafis_purchase": nafis,
        "wallet_share_pct": round(share_pct, 4) if share_pct is not None else None,
        "headroom_amount": headroom,
    }


def calc_complaint_severity(customer_id: str, ctx: RuleContext) -> dict:
    complaints = ctx.complaints_by_customer.get(customer_id, [])
    weighted_score = sum(SEVERITY_WEIGHT.get(c["severity"], 0) for c in complaints)
    open_count = sum(1 for c in complaints if c["status"] != "بسته‌شده")
    critical_count = sum(1 for c in complaints if c["severity"] == "بحرانی")
    return {
        "complaint_count": len(complaints),
        "weighted_severity_score": weighted_score,
        "open_complaint_count": open_count,
        "critical_complaint_count": critical_count,
    }
