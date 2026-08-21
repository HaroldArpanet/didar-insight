"""
Exercises the real per-customer graph executor against a small synthetic
dataset (not the full golden DATASET.xlsx load — that's exercised live via
`manage.py run_golden_ruleset` against the reference org, see
docs/FINAL_REPORT.md for those real results). `skip_llm=True` keeps this
deterministic and network-free for CI; the decision-explanation LLM path
itself is covered by apps.intelligence.tests.test_client (mocked) and by
the real DeepSeek calls made during the golden run.
"""
import datetime as dt
import uuid
from decimal import Decimal

import pytest

from apps.core.rls import set_session_org_context
from apps.datapipeline.models import Customer, Invoice, Product, SalesLine
from apps.rules_engine.engine import run_golden_rule_set
from apps.rules_engine.models import DecisionRecord, RuleRun, RuleRunNodeLog, RuleSet, RuleSetVersion
from apps.tenancy.models import Organization

pytestmark = pytest.mark.django_db


@pytest.fixture
def org_with_one_customer():
    org = Organization.objects.create(name="Engine Test Org", slug="engine-test-org")
    set_session_org_context(org.id)

    customer = Customer.objects.create(organization=org, source_id="C1", customer_status="فعال")
    product = Product.objects.create(organization=org, source_id="P1")
    invoice = Invoice.objects.create(organization=org, source_id="INV1", customer=customer, invoice_date=dt.date(2022, 1, 1))
    SalesLine.objects.create(
        organization=org, source_id="SL1", customer=customer, product=product, invoice=invoice,
        quantity=Decimal("10"), unit_price=Decimal("100"), total_amount=Decimal("1000"),
        sale_date=dt.date(2022, 1, 1), month_code="M01", year_code="SY01",
    )
    return org, customer


@pytest.fixture
def rule_set_version(org_with_one_customer):
    org, _ = org_with_one_customer
    rule_set = RuleSet.objects.create(organization=org, name="Test Rule Set")
    return RuleSetVersion.objects.create(
        organization=org, rule_set=rule_set, version_number=1,
        graph_definition={"nodes": [], "edges": []}, authored_by=RuleSetVersion.AuthoredBy.HUMAN,
        status=RuleSetVersion.Status.APPROVED,
    )


def test_run_produces_one_decision_per_customer(org_with_one_customer, rule_set_version):
    org, customer = org_with_one_customer
    run = RuleRun.objects.create(organization=org, rule_set_version=rule_set_version)

    run_golden_rule_set(run=run, skip_llm=True)

    run.refresh_from_db()
    assert run.status == RuleRun.Status.SUCCEEDED
    assert run.customers_processed == 1

    decision = DecisionRecord.objects.get(run=run, customer=customer)
    assert decision.category in ("GROW", "PROTECT", "FIX", "REDUCE")
    assert decision.explanation_fa
    assert decision.recommendation_fa


def test_run_logs_every_node_for_the_customer(org_with_one_customer, rule_set_version):
    org, customer = org_with_one_customer
    run = RuleRun.objects.create(organization=org, rule_set_version=rule_set_version)

    run_golden_rule_set(run=run, skip_llm=True)

    node_ids = set(
        RuleRunNodeLog.objects.filter(run=run, customer=customer).values_list("node_id", flat=True)
    )
    assert node_ids == {
        "calc_rfm", "calc_real_margin", "calc_wallet_headroom",
        "calc_complaint_severity", "categorize", "decision_explain",
    }


def test_flagged_identity_customer_is_marked_low_confidence(org_with_one_customer, rule_set_version):
    org, customer = org_with_one_customer
    customer.is_flagged_identity = True
    customer.save(update_fields=["is_flagged_identity"])

    run = RuleRun.objects.create(organization=org, rule_set_version=rule_set_version)
    run_golden_rule_set(run=run, skip_llm=True)

    decision = DecisionRecord.objects.get(run=run, customer=customer)
    assert decision.is_low_confidence is True


def test_no_sales_data_customer_still_gets_a_decision_not_a_crash(rule_set_version):
    org = rule_set_version.organization
    set_session_org_context(org.id)
    empty_customer = Customer.objects.create(organization=org, source_id="EMPTY", customer_status="فعال")
    run = RuleRun.objects.create(organization=org, rule_set_version=rule_set_version)

    run_golden_rule_set(run=run, skip_llm=True)

    decision = DecisionRecord.objects.get(run=run, customer=empty_customer)
    assert decision.category in ("GROW", "PROTECT", "FIX", "REDUCE")
