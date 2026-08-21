"""
Proves the multi-tenant isolation boundary is enforced by Postgres RLS
itself — not by application-layer filtering that a bug could bypass.
Required deliverable per section 10 of the master spec: "an explicit test
that proves org A cannot read org B's data even via a crafted query."

Every test here talks to the database using the exact same DB role Django's
'default' connection uses (didar_app — non-superuser, FORCE ROW LEVEL
SECURITY on its own tables) and manipulates the `app.current_org_id`
session variable directly, the same mechanism
apps.tenancy.middleware.TenantScopeMiddleware uses per-request. No mocking:
these are real queries against a real Postgres RLS policy.
"""
import pytest
from django.db import DatabaseError, connection, transaction

from apps.core.rls import set_session_org_context
from apps.datapipeline.models import Customer
from apps.tenancy.models import Organization

pytestmark = pytest.mark.django_db


def _clear_org_context():
    set_session_org_context("")


@pytest.fixture
def two_orgs():
    org_a = Organization.objects.create(name="Org A", slug="org-a-rls-test")
    org_b = Organization.objects.create(name="Org B", slug="org-b-rls-test")

    set_session_org_context(org_a.id)
    customer_a = Customer.objects.create(organization=org_a, source_id="A-CUST-1", customer_status="فعال")

    set_session_org_context(org_b.id)
    customer_b = Customer.objects.create(organization=org_b, source_id="B-CUST-1", customer_status="فعال")

    _clear_org_context()
    return org_a, org_b, customer_a, customer_b


def test_org_b_session_cannot_see_org_a_rows_via_orm(two_orgs):
    org_a, org_b, customer_a, customer_b = two_orgs
    set_session_org_context(org_b.id)

    visible = list(Customer.objects.all())

    assert customer_b in visible
    assert customer_a not in visible
    assert all(c.organization_id == org_b.id for c in visible)


def test_org_b_session_cannot_fetch_org_a_row_by_id_directly(two_orgs):
    """A 'crafted query' targeting a known ID directly — RLS must still hide it."""
    org_a, org_b, customer_a, customer_b = two_orgs
    set_session_org_context(org_b.id)

    assert not Customer.objects.filter(id=customer_a.id).exists()
    assert Customer.objects.filter(id=customer_a.id).first() is None


def test_org_b_session_cannot_see_org_a_rows_via_raw_sql(two_orgs):
    """Bypassing the ORM entirely with raw SQL still hits the same RLS policy."""
    org_a, org_b, customer_a, customer_b = two_orgs
    set_session_org_context(org_b.id)

    with connection.cursor() as cursor:
        cursor.execute("SELECT source_id FROM datapipeline_customer")
        rows = [r[0] for r in cursor.fetchall()]

    assert "B-CUST-1" in rows
    assert "A-CUST-1" not in rows


def test_no_org_context_sees_nothing_fail_closed(two_orgs):
    """If the session variable is never set (e.g. a middleware bug), RLS
    must deny all rows rather than default to visible."""
    org_a, org_b, customer_a, customer_b = two_orgs
    _clear_org_context()

    assert Customer.objects.count() == 0


def test_cannot_insert_a_row_claiming_a_different_org(two_orgs):
    """WITH CHECK blocks cross-tenant writes, not just reads."""
    org_a, org_b, customer_a, customer_b = two_orgs
    set_session_org_context(org_b.id)

    with pytest.raises(DatabaseError):
        with transaction.atomic():
            Customer.objects.create(organization=org_a, source_id="SPOOFED", customer_status="فعال")

    set_session_org_context(org_a.id)
    assert not Customer.objects.filter(source_id="SPOOFED").exists()


def test_switching_context_mid_session_switches_visibility(two_orgs):
    """Same connection, org context changed between queries — proves the
    boundary is session-state driven, not connection-pool-per-tenant."""
    org_a, org_b, customer_a, customer_b = two_orgs

    set_session_org_context(org_a.id)
    assert list(Customer.objects.values_list("source_id", flat=True)) == ["A-CUST-1"]

    set_session_org_context(org_b.id)
    assert list(Customer.objects.values_list("source_id", flat=True)) == ["B-CUST-1"]
