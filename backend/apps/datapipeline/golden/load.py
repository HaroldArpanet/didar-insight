"""
The golden, Claude-authored reference pipeline (section 0/3.2/14 of the
master spec): hand-authored, hand-reviewed transform code for every sheet in
DATASET.xlsx, run once against the real dataset for the reference
organization. This is what apps/rules_engine's golden rule set is tested
against, and what the demo script walks through end to end.

Every OTHER organization's pipelines are authored dynamically at runtime by
the configured runtime LLM provider (DeepSeek by default) — see
apps/datapipeline/services/authoring.py and docs/architecture/intelligence.md
for why the split exists.

Encodes every domain rule from section 3.5:
  - Sales/Collections are never joined directly on invoice number; both
    join through Invoice. (Enforced structurally: SalesLine.invoice and
    Collection.invoice are both FKs to Invoice, no direct SalesLine<->
    Collection relation exists anywhere in the schema.)
  - available_at is carried through on every event-sourced row.
  - CostComponent (realized) and MonthlyCostEstimate (estimated) are two
    separate tables/tags, never blended.
  - CrmInteraction keeps only the latest Record_Version per Interaction_ID.
  - Customer.is_flagged_identity / identity_flag_reason flag the 20
    CRM_MASTER (CUST-XXX) rows instead of force-matching them to the 624
    MDM customers they share no key with.
"""
import logging
import uuid

import pandas as pd
from django.db import transaction

from apps.datapipeline.golden.dates import parse_date_flexible, parse_datetime_flexible
from apps.datapipeline.models import (
    Collection,
    Complaint,
    ComplaintSalesLineLink,
    CostComponent,
    CrmInteraction,
    Customer,
    DevelopmentRequest,
    HembaftLot,
    Invoice,
    LotQuality,
    MarketSignal,
    MonthlyCostEstimate,
    Offer,
    Product,
    SalesLine,
    WalletShare,
)

logger = logging.getLogger("apps.datapipeline.golden")

BATCH = 2000


def _num(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    return v


def _text(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    return str(v).strip()


def _bool_fa(v, true_value="بله"):
    return _text(v) == true_value


@transaction.atomic
def load_all(xlsx_path: str, organization) -> dict:
    """Loads every sheet, in FK-dependency order. Returns a summary dict
    matching what a PipelineRun.summary would record."""
    xl = pd.ExcelFile(xlsx_path)
    summary = {}

    summary["customers"] = load_customers(xl, organization)
    summary["products"] = load_products(xl, organization)
    summary["invoices"] = load_invoices(xl, organization)
    summary["hembaft_lots"] = load_hembaft_lots(xl, organization)
    summary["sales_lines"] = load_sales_lines(xl, organization)
    summary["cost_components"] = load_cost_components(xl, organization)
    summary["monthly_cost_estimates"] = load_monthly_cost_estimates(xl, organization)
    summary["collections"] = load_collections(xl, organization)
    summary["complaints"] = load_complaints(xl, organization)
    summary["complaint_links"] = load_complaint_links(xl, organization)
    summary["crm_interactions"] = load_crm_interactions(xl, organization)
    summary["development_requests"] = load_development_requests(xl, organization)
    summary["lot_quality"] = load_lot_quality(xl, organization)
    summary["offers"] = load_offers(xl, organization)
    summary["wallet_share"] = load_wallet_share(xl, organization)
    summary["market_signals"] = load_market_signals(xl, organization)
    return summary


def load_customers(xl, organization) -> dict:
    df = xl.parse("مشتریان")
    objs = []
    flagged = 0
    for _, row in df.iterrows():
        source_system = _text(row["Source_System"])
        is_flagged = source_system == "CRM_MASTER"
        if is_flagged:
            flagged += 1
        raw_date = _text(row["Relationship_Start_Date"])
        objs.append(
            Customer(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Customer_ID"]),
                location_id=_text(row["Location_ID"]),
                customer_segment=_text(row["Customer_Segment"]),
                relationship_start_date=parse_date_flexible(row["Relationship_Start_Date"]),
                relationship_start_date_raw=raw_date,
                credit_limit=_num(row["Credit_Limit"]),
                payment_terms_days=_num(row["Payment_Terms_Days"]),
                customer_status=_text(row["Customer_Status"]),
                is_active=_text(row["Customer_Status"]) == "فعال",
                source_system=source_system,
                sales_rep_id=_text(row["Sales_Rep_ID"]),
                is_flagged_identity=is_flagged,
                identity_flag_reason=(
                    "Customer_ID سازمان مرجع CRM_MASTER است و کلید مشترکی با مستر اصلی مشتریان (MDM) ندارد؛ "
                    "الگوی تاریخ جلالی و سقف اعتبار چرخشی نشان می‌دهد این رکورد احتمالاً تکرار یک مشتری واقعی "
                    "است، نه یک مشتری جدید. این رکورد به‌جای تطبیق حدسی، به‌عنوان مبهم علامت‌گذاری شده است."
                    if is_flagged
                    else ""
                ),
            )
        )
    Customer.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "flagged_identity": flagged}


def load_products(xl, organization) -> dict:
    df = xl.parse("محصولات")
    objs = [
        Product(
            id=uuid.uuid4(),
            organization=organization,
            source_id=_text(row["Product_ID"]),
            description=_text(row["شرح کالا"]),
            quality_class_id=_text(row["Quality_Class_ID"]),
            luster_class=_text(row["دسته بندی براقیت"]),
            product_family=_text(row["گروه کالا"]),
            color_group=_text(row["گروه رنگ"]),
            denier_subgroup=_text(row["زیرگروه کالا"]),
            source_system=_text(row["Source_System"]),
        )
        for _, row in df.iterrows()
    ]
    Product.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs)}


def load_invoices(xl, organization) -> dict:
    df = xl.parse("فاکتورها")
    cust_map = dict(Customer.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        cust_id = cust_map.get(_text(row["Customer_ID"]))
        if cust_id is None:
            skipped += 1
            continue
        objs.append(
            Invoice(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["شماره فاکتور"]),
                invoice_date=parse_date_flexible(row["تاریخ"]),
                customer_id=cust_id,
                month_code=_text(row["ماه"]),
                year_code=_text(row["سال"]),
                available_at=parse_date_flexible(row["Available_At"]),
                source_system=_text(row["Source_System"]),
            )
        )
    Invoice.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_customer": skipped}


def load_hembaft_lots(xl, organization) -> dict:
    df = xl.parse("همبافت_لات")
    prod_map = dict(Product.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        prod_id = prod_map.get(_text(row["Product_ID"]))
        if prod_id is None:
            skipped += 1
            continue
        objs.append(
            HembaftLot(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Hembaft_Lot_Key"]),
                hembaft_id=_num(row["Hembaft_ID"]),
                lot_id=_text(row["Lot_ID"]),
                product_id=prod_id,
                first_observed_date=parse_date_flexible(row["First_Observed_Date"]),
                available_at=parse_date_flexible(row["Available_At"]),
                source_system=_text(row["Source_System"]),
            )
        )
    HembaftLot.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_product": skipped}


def load_sales_lines(xl, organization) -> dict:
    df = xl.parse("فروش")
    cust_map = dict(Customer.objects.filter(organization=organization).values_list("source_id", "id"))
    prod_map = dict(Product.objects.filter(organization=organization).values_list("source_id", "id"))
    inv_map = dict(Invoice.objects.filter(organization=organization).values_list("source_id", "id"))
    hl_map = dict(HembaftLot.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        cust_id = cust_map.get(_text(row["Customer_ID"]))
        prod_id = prod_map.get(_text(row["Product_ID"]))
        inv_id = inv_map.get(_text(row["شماره فاکتور"]))
        if not (cust_id and prod_id and inv_id):
            skipped += 1
            continue
        hlk = _text(row["Hembaft_Lot_Key"])
        objs.append(
            SalesLine(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Sales_Line_ID"]),
                invoice_line_no=_num(row["ردیف فاکتور"]),
                sale_date=parse_date_flexible(row["تاریخ"]),
                payment_type=_text(row["نوع پرداخت"]),
                customer_id=cust_id,
                product_id=prod_id,
                quality_class_id=_text(row["Quality_Class_ID"]),
                quantity=_num(row["مقدار"]),
                unit_price=_num(row["قیمت فی فروش"]),
                total_amount=_num(row["مبلغ کل"]),
                invoice_id=inv_id,
                month_code=_text(row["ماه"]),
                year_code=_text(row["سال"]),
                luster_class=_text(row["دسته بندی براقیت"]),
                product_family=_text(row["گروه کالا"]),
                color_group=_text(row["گروه رنگ"]),
                denier_subgroup=_text(row["زیرگروه کالا"]),
                lot_id=_text(row["Lot_ID"]),
                hembaft_id=_num(row["Hembaft_ID"]),
                hembaft_lot_id=hl_map.get(hlk) if hlk else None,
                available_at=parse_date_flexible(row["Available_At"]),
                source_system=_text(row["Source_System"]),
            )
        )
    SalesLine.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_fk": skipped}


def load_cost_components(xl, organization) -> dict:
    df = xl.parse("اجزای_هزینه_تحقق")
    sl_map = dict(SalesLine.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        sl_id = sl_map.get(_text(row["Sales_Line_ID"]))
        if sl_id is None:
            skipped += 1
            continue
        objs.append(
            CostComponent(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Cost_Record_ID"]),
                sales_line_id=sl_id,
                invoice_number=_text(row["شماره فاکتور"]),
                product_source_id=_text(row["Product_ID"]),
                unit_cost=_num(row["هزینه کل به ازای واحد"]),
                returned_qty=_num(row["مقدار برگشتی"]) or 0,
                returned_amount=_num(row["مبلغ برگشتی"]) or 0,
                cost_close_date=parse_date_flexible(row["Cost_Close_Date"]),
                available_at=parse_date_flexible(row["Available_At"]),
                source_system=_text(row["Source_System"]),
                cost_basis="realized",
            )
        )
    CostComponent.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_sales_line": skipped}


def load_monthly_cost_estimates(xl, organization) -> dict:
    df = xl.parse("برآورد_هزینه_ماهانه")
    prod_map = dict(Product.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        prod_id = prod_map.get(_text(row["Product_ID"]))
        if prod_id is None:
            skipped += 1
            continue
        objs.append(
            MonthlyCostEstimate(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Estimate_ID"]),
                product_id=prod_id,
                month_key=_text(row["Month_Key"]),
                available_at=parse_date_flexible(row["Available_At"]),
                unit_cost_estimate=_num(row["هزینه کل برآوردی به ازای واحد"]),
                estimate_version=_text(row["Estimate_Version"]),
                source_system=_text(row["Source_System"]),
                cost_basis="estimated",
            )
        )
    MonthlyCostEstimate.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_product": skipped}


def load_collections(xl, organization) -> dict:
    df = xl.parse("وصول")
    cust_map = dict(Customer.objects.filter(organization=organization).values_list("source_id", "id"))
    inv_map = dict(Invoice.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        cust_id = cust_map.get(_text(row["Customer_ID"]))
        inv_id = inv_map.get(_text(row["شماره فاکتور"]))
        if not (cust_id and inv_id):
            skipped += 1
            continue
        objs.append(
            Collection(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Collection_ID"]),
                customer_id=cust_id,
                invoice_id=inv_id,
                invoice_date=parse_date_flexible(row["تاریخ فاکتور"]),
                due_date=parse_date_flexible(row["تاریخ سررسید"]),
                collection_event_date=parse_date_flexible(row["تاریخ رویداد وصول"]),
                available_at=parse_date_flexible(row["Available_At"]),
                collected_amount=_num(row["مبلغ وصول"]),
                days_late=_num(row["روز تأخیر"]) or 0,
                bounced_check=_bool_fa(row["چک برگشتی"]),
                source_system=_text(row["Source_System"]),
            )
        )
    Collection.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_fk": skipped}


def load_complaints(xl, organization) -> dict:
    df = xl.parse("شکایات")
    cust_map = dict(Customer.objects.filter(organization=organization).values_list("source_id", "id"))
    prod_map = dict(Product.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        cust_id = cust_map.get(_text(row["Customer_ID"]))
        prod_id = prod_map.get(_text(row["Product_ID"]))
        if not (cust_id and prod_id):
            skipped += 1
            continue
        objs.append(
            Complaint(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Complaint_ID"]),
                customer_id=cust_id,
                product_id=prod_id,
                product_family=_text(row["گروه کالا"]),
                title=_text(row["Complaint_Title"]),
                text=_text(row["Complaint_Text"]),
                hembaft_reference=_text(row["Hembaft_Reference"]),
                severity=_text(row["Severity"]),
                # 'Source_Type' is documented in METADATA.xlsx but does not actually exist in
                # DATASET.xlsx (see docs/architecture/datapipeline.md "known limitations" —
                # a second, smaller documentation/data drift found alongside the CUST-XXX issue).
                source_type="",
                reported_at=parse_date_flexible(row["Created_At"]),
                available_at=parse_date_flexible(row["Available_At"]),
                status=_text(row["Complaint_Status"]),
                resolved_at=parse_date_flexible(row["Resolved_At"]),
                resolution_available_at=parse_date_flexible(row["Resolution_Available_At"]),
                resolution_text=_text(row["Resolution_Text"]),
                source_system=_text(row["Source_System"]),
            )
        )
    Complaint.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_fk": skipped}


def load_complaint_links(xl, organization) -> dict:
    df = xl.parse("اتصال_شکایت")
    cmp_map = dict(Complaint.objects.filter(organization=organization).values_list("source_id", "id"))
    sl_map = dict(SalesLine.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        cmp_id = cmp_map.get(_text(row["Complaint_ID"]))
        sl_id = sl_map.get(_text(row["Sales_Line_ID"]))
        if not (cmp_id and sl_id):
            skipped += 1
            continue
        objs.append(
            ComplaintSalesLineLink(
                id=uuid.uuid4(),
                organization=organization,
                complaint_id=cmp_id,
                sales_line_id=sl_id,
                invoice_number=_text(row["شماره فاکتور"]),
                customer_source_id=_text(row["Customer_ID"]),
                product_source_id=_text(row["Product_ID"]),
                hembaft_id=_num(row["Hembaft_ID"]),
                lot_id=_text(row["Lot_ID"]),
                hembaft_lot_key=_text(row["Hembaft_Lot_Key"]),
                purchase_date=parse_date_flexible(row["Purchase_Date"]),
                quantity=_num(row["مقدار"]),
                returned_qty=_num(row["مقدار برگشتی"]) or 0,
                complaint_result=_text(row["Complaint_Result"]),
                link_available_at=parse_date_flexible(row["Link_Available_At"]),
            )
        )
    ComplaintSalesLineLink.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_fk": skipped}


def load_crm_interactions(xl, organization) -> dict:
    """Keeps only the latest Record_Version per Interaction_ID (section 3.5)."""
    df = xl.parse("تعاملات_CRM")
    latest_idx = df.groupby("Interaction_ID")["Record_Version"].idxmax()
    df = df.loc[latest_idx]
    dropped = len(xl.parse("تعاملات_CRM")) - len(df)

    cust_map = dict(Customer.objects.filter(organization=organization).values_list("source_id", "id"))
    prod_map = dict(Product.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        cust_id = cust_map.get(_text(row["Customer_ID"]))
        if cust_id is None:
            skipped += 1
            continue
        prod_source = _text(row["Product_ID"])
        objs.append(
            CrmInteraction(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Interaction_ID"]),
                record_version=_num(row["Record_Version"]),
                customer_id=cust_id,
                product_id=prod_map.get(prod_source) if prod_source else None,
                event_time=parse_datetime_flexible(row["Event_Time"]),
                available_at=parse_date_flexible(row["Available_At"]),
                source_updated_at=parse_datetime_flexible(row["Updated_At"]),
                # 'Channel' is documented in METADATA.xlsx but does not actually exist in
                # DATASET.xlsx — same documentation/data drift as complaints.Source_Type.
                channel="",
                interaction_type=_text(row["Interaction_Type"]),
                summary_text=_text(row["Summary_Text"]),
                next_action=_text(row["Next_Action"]),
                record_status=_text(row["Record_Status"]),
                source_system=_text(row["Source_System"]),
                sales_rep_id=_text(row["Sales_Rep_ID"]),
            )
        )
    CrmInteraction.objects.bulk_create(objs, batch_size=BATCH)
    return {
        "rows_in": len(df) + dropped,
        "rows_out": len(objs),
        "dropped_superseded_versions": dropped,
        "skipped_unresolved_customer": skipped,
    }


def load_development_requests(xl, organization) -> dict:
    df = xl.parse("درخواست_توسعه")
    cust_map = dict(Customer.objects.filter(organization=organization).values_list("source_id", "id"))
    prod_map = dict(Product.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        cust_id = cust_map.get(_text(row["Customer_ID"]))
        prod_id = prod_map.get(_text(row["Product_ID"]))
        if not (cust_id and prod_id):
            skipped += 1
            continue
        objs.append(
            DevelopmentRequest(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Request_ID"]),
                customer_id=cust_id,
                product_id=prod_id,
                requested_at=parse_date_flexible(row["Created_At"]),
                available_at=parse_date_flexible(row["Available_At"]),
                request_type=_text(row["Request_Type"]),
                requirement_text=_text(row["Requirement_Text"]),
                # 'Priority' is documented in METADATA.xlsx but does not actually exist in
                # DATASET.xlsx — same documentation/data drift as complaints.Source_Type.
                priority="",
                decision_at=parse_date_flexible(row["Decision_At"]),
                status=_text(row["Status"]),
                outcome_text=_text(row["Outcome_Text"]),
                owner_unit=_text(row["Owner_Unit"]),
                source_system=_text(row["Source_System"]),
            )
        )
    DevelopmentRequest.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_fk": skipped}


def load_lot_quality(xl, organization) -> dict:
    df = xl.parse("کیفیت_لات")
    sl_map = dict(SalesLine.objects.filter(organization=organization).values_list("source_id", "id"))
    prod_map = dict(Product.objects.filter(organization=organization).values_list("source_id", "id"))
    hl_map = dict(HembaftLot.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        sl_id = sl_map.get(_text(row["Sales_Line_ID"]))
        prod_id = prod_map.get(_text(row["Product_ID"]))
        if not (sl_id and prod_id):
            skipped += 1
            continue
        hlk = _text(row["Hembaft_Lot_Key"])
        objs.append(
            LotQuality(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Quality_Record_ID"]),
                sales_line_id=sl_id,
                lot_id=_text(row["Lot_ID"]),
                hembaft_id=_num(row["Hembaft_ID"]),
                hembaft_lot_id=hl_map.get(hlk) if hlk else None,
                product_id=prod_id,
                production_date=parse_date_flexible(row["Production_Date"]),
                measured_at=parse_date_flexible(row["Measured_At"]),
                available_at=parse_date_flexible(row["Available_At"]),
                tensile_strength_cn_dtex=_num(row["Tensile_Strength_cN_dtex"]),
                elongation_pct=_num(row["Elongation_Pct"]),
                evenness_cv_pct=_num(row["Evenness_CV_Pct"]),
                oil_pickup_pct=_num(row["Oil_Pickup_Pct"]),
                sample_count=_num(row["Sample_Count"]),
                lab_result=_text(row["Lab_Result"]),
                source_system=_text(row["Source_System"]),
            )
        )
    LotQuality.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_fk": skipped}


def load_offers(xl, organization) -> dict:
    df = xl.parse("آفرها")
    cust_map = dict(Customer.objects.filter(organization=organization).values_list("source_id", "id"))
    prod_map = dict(Product.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        cust_id = cust_map.get(_text(row["Customer_ID"]))
        prod_id = prod_map.get(_text(row["Product_ID"]))
        if not (cust_id and prod_id):
            skipped += 1
            continue
        objs.append(
            Offer(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Offer_ID"]),
                customer_id=cust_id,
                offer_date=parse_date_flexible(row["Offer_Date"]),
                available_at=parse_date_flexible(row["Available_At"]),
                product_id=prod_id,
                product_family=_text(row["گروه کالا"]),
                base_price=_num(row["Base_Price_per_unit"]),
                offered_price=_num(row["Offered_Price_per_unit"]),
                discount_pct=_num(row["Offer_Discount_Pct"]),
                offer_type=_text(row["Offer_Type"]),
                validity_days=_num(row["Validity_Days"]),
                offer_reason=_text(row["Offer_Reason"]),
                result=_text(row["Result"]),
                decision_at=parse_date_flexible(row["Decision_At"]),
                decision_available_at=parse_date_flexible(row["Decision_Available_At"]),
                source_system=_text(row["Source_System"]),
            )
        )
    Offer.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_fk": skipped}


def load_wallet_share(xl, organization) -> dict:
    df = xl.parse("سهم_سبد")
    cust_map = dict(Customer.objects.filter(organization=organization).values_list("source_id", "id"))
    objs, skipped = [], 0
    for _, row in df.iterrows():
        cust_id = cust_map.get(_text(row["Customer_ID"]))
        if cust_id is None:
            skipped += 1
            continue
        objs.append(
            WalletShare(
                id=uuid.uuid4(),
                organization=organization,
                customer_id=cust_id,
                month_key=_text(row["Month_Key"]),
                available_at=parse_date_flexible(row["Available_At"]),
                estimated_total_purchase=_num(row["Estimated_Total_Purchase"]),
                nafis_purchase=_num(row["Nafis_Purchase"]),
                main_competitor=_text(row["Main_Competitor"]),
                estimate_source=_text(row["Estimate_Source"]),
                source_system=_text(row["Source_System"]),
            )
        )
    WalletShare.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs), "skipped_unresolved_customer": skipped}


def load_market_signals(xl, organization) -> dict:
    df = xl.parse("سیگنال_بازار")
    cust_map = dict(Customer.objects.filter(organization=organization).values_list("source_id", "id"))
    objs = []
    for _, row in df.iterrows():
        cust_source = _text(row["Customer_ID"])
        objs.append(
            MarketSignal(
                id=uuid.uuid4(),
                organization=organization,
                source_id=_text(row["Week_ID"]),
                report_date=parse_date_flexible(row["Report_Date"]),
                available_at=parse_date_flexible(row["Available_At"]),
                product_market=_text(row["Product_Market"]),
                customer_id=cust_map.get(cust_source) if cust_source else None,
                competitor=_text(row["Competitor"]),
                customer_signal=_text(row["Customer_Signal"]),
                price_index=_num(row["Price_Index"]),
                demand_change=_text(row["Demand_Change"]),
                market_trend=_text(row["Market_Trend"]),
                analysis=_text(row["Analysis"]),
                source_system=_text(row["Source_System"]),
            )
        )
    MarketSignal.objects.bulk_create(objs, batch_size=BATCH)
    return {"rows_in": len(df), "rows_out": len(objs)}
