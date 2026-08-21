"""
Writes sandbox-validated JSON records into the fixed normalized target
schema (apps.datapipeline.models.domain) — this is the "target normalized
schema" the master spec refers to; it does not change per organization, only
the source file shape does, which is exactly why the LLM's job is mapping
into it rather than inventing a new schema per customer.

Wired up for `customers` end to end as the demonstrable dynamic-authoring
path (see docs/architecture/datapipeline.md "known limitations" for why the
other 15 domains use the golden pipeline only in this build — same pattern,
not yet repeated for every table).
"""
import uuid

from apps.datapipeline.golden.dates import parse_date_flexible
from apps.datapipeline.models import Customer


def write_customers(records: list[dict], organization) -> dict:
    existing = set(Customer.objects.filter(organization=organization).values_list("source_id", flat=True))
    objs = []
    flagged = 0
    for r in records:
        source_id = str(r.get("source_id") or "").strip()
        if not source_id or source_id in existing:
            continue
        existing.add(source_id)
        source_system = str(r.get("source_system") or "").strip()
        is_flagged = source_system == "CRM_MASTER"
        flagged += int(is_flagged)
        objs.append(
            Customer(
                id=uuid.uuid4(),
                organization=organization,
                source_id=source_id,
                location_id=str(r.get("location_id") or ""),
                customer_segment=str(r.get("customer_segment") or ""),
                relationship_start_date=parse_date_flexible(r.get("relationship_start_date")),
                relationship_start_date_raw=str(r.get("relationship_start_date") or ""),
                credit_limit=r.get("credit_limit"),
                payment_terms_days=r.get("payment_terms_days"),
                customer_status=str(r.get("customer_status") or ""),
                is_active=str(r.get("customer_status") or "") == "فعال",
                source_system=source_system,
                sales_rep_id=str(r.get("sales_rep_id") or ""),
                is_flagged_identity=is_flagged,
                identity_flag_reason=(
                    "منبع این رکورد با مستر اصلی مشتریان قابل تطبیق قطعی نیست؛ به‌جای حدس زدن علامت‌گذاری شد."
                    if is_flagged else ""
                ),
            )
        )
    Customer.objects.bulk_create(objs, batch_size=2000)
    return {"rows_written": len(objs), "flagged_identity": flagged}


WRITERS = {"customers": write_customers}
