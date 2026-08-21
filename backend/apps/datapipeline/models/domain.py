"""
Normalized, per-organization domain tables. This is the target schema every
generated pipeline (golden or dynamically LLM-authored) writes into — see
docs/architecture/datapipeline.md for the mapping from each DATASET.xlsx
sheet to the table below, and the specific cleaning rules baked into every
pipeline-authoring prompt (section 3.5 of the master build spec):

  - Sales and Collections are never joined directly on invoice number; both
    join through Invoice. Consumers (apps.rules_engine) aggregate at the
    invoice grain themselves rather than relying on a pre-joined table.
  - Every event-sourced table keeps its `available_at` field — a row is only
    usable from that date forward (as-of correctness).
  - Realized cost (CostComponent) and estimated cost (MonthlyCostEstimate)
    are two separate tables/tags, never blended into one number silently.
  - CrmInteraction stores only the latest Record_Version per Interaction_ID
    — older versions are dropped at pipeline time, not query time.
  - Customer.is_flagged_identity / identity_flag_reason surface the
    CUST-XXX / CRM_MASTER identity-resolution ambiguity described in
    section 0 of the master spec, rather than silently guessing a match.
"""
from django.db import models

from apps.core.models import TenantScopedModel


class Customer(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    location_id = models.CharField(max_length=32, blank=True)
    customer_segment = models.CharField(max_length=8, blank=True)
    relationship_start_date = models.DateField(null=True, blank=True)
    relationship_start_date_raw = models.CharField(max_length=32, blank=True)
    credit_limit = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    payment_terms_days = models.IntegerField(null=True, blank=True)
    customer_status = models.CharField(max_length=16, blank=True)
    is_active = models.BooleanField(default=True)
    source_system = models.CharField(max_length=32, blank=True)
    sales_rep_id = models.CharField(max_length=32, blank=True)

    is_flagged_identity = models.BooleanField(
        default=False,
        help_text="True when this Customer_ID cannot be confidently resolved against the "
        "primary MDM master (e.g. CRM_MASTER-sourced rows with no shared key). "
        "Decisions involving flagged customers must surface this in the UI, never silently guess.",
    )
    identity_flag_reason = models.TextField(blank=True)

    class Meta:
        db_table = "datapipeline_customer"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_customer_org_source_id")
        ]
        indexes = [models.Index(fields=["organization", "source_id"])]

    def __str__(self):
        return self.source_id


class Product(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    description = models.CharField(max_length=255, blank=True)
    quality_class_id = models.CharField(max_length=64, blank=True)
    luster_class = models.CharField(max_length=64, blank=True)
    product_family = models.CharField(max_length=64, blank=True)
    color_group = models.CharField(max_length=64, blank=True)
    denier_subgroup = models.CharField(max_length=64, blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_product"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_product_org_source_id")
        ]

    def __str__(self):
        return self.source_id


class Invoice(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    invoice_date = models.DateField(null=True, blank=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="invoices")
    month_code = models.CharField(max_length=8, blank=True)
    year_code = models.CharField(max_length=8, blank=True)
    available_at = models.DateField(null=True, blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_invoice"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_invoice_org_source_id")
        ]
        indexes = [models.Index(fields=["organization", "customer"])]

    def __str__(self):
        return self.source_id


class HembaftLot(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    hembaft_id = models.BigIntegerField(null=True, blank=True)
    lot_id = models.CharField(max_length=64, blank=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="hembaft_lots")
    first_observed_date = models.DateField(null=True, blank=True)
    available_at = models.DateField(null=True, blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_hembaftlot"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_hembaftlot_org_source_id")
        ]


class SalesLine(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    invoice_line_no = models.IntegerField(null=True, blank=True)
    sale_date = models.DateField(null=True, blank=True)
    payment_type = models.CharField(max_length=32, blank=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="sales_lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="sales_lines")
    quality_class_id = models.CharField(max_length=64, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    total_amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="sales_lines")
    month_code = models.CharField(max_length=8, blank=True)
    year_code = models.CharField(max_length=8, blank=True)
    luster_class = models.CharField(max_length=64, blank=True)
    product_family = models.CharField(max_length=64, blank=True)
    color_group = models.CharField(max_length=64, blank=True)
    denier_subgroup = models.CharField(max_length=64, blank=True)
    lot_id = models.CharField(max_length=64, blank=True)
    hembaft_id = models.BigIntegerField(null=True, blank=True)
    hembaft_lot = models.ForeignKey(
        HembaftLot, on_delete=models.SET_NULL, related_name="sales_lines", null=True, blank=True
    )
    available_at = models.DateField(null=True, blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_salesline"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_salesline_org_source_id")
        ]
        indexes = [
            models.Index(fields=["organization", "customer"]),
            models.Index(fields=["organization", "invoice"]),
        ]


class CostComponent(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    sales_line = models.ForeignKey(SalesLine, on_delete=models.PROTECT, related_name="cost_components")
    invoice_number = models.CharField(max_length=64, blank=True)
    product_source_id = models.CharField(max_length=64, blank=True)
    unit_cost = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    returned_qty = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    returned_amount = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    cost_close_date = models.DateField(null=True, blank=True)
    available_at = models.DateField(null=True, blank=True)
    source_system = models.CharField(max_length=32, blank=True)
    cost_basis = models.CharField(max_length=16, default="realized")

    class Meta:
        db_table = "datapipeline_costcomponent"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_costcomponent_org_source_id")
        ]


class MonthlyCostEstimate(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="monthly_cost_estimates")
    month_key = models.CharField(max_length=16, blank=True)
    available_at = models.DateField(null=True, blank=True)
    unit_cost_estimate = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    estimate_version = models.CharField(max_length=32, blank=True)
    source_system = models.CharField(max_length=32, blank=True)
    cost_basis = models.CharField(max_length=16, default="estimated")

    class Meta:
        db_table = "datapipeline_monthlycostestimate"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_monthlycost_org_source_id")
        ]
        indexes = [models.Index(fields=["organization", "product", "month_key"])]


class Collection(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="collections")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="collections")
    invoice_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    collection_event_date = models.DateField(null=True, blank=True)
    available_at = models.DateField(null=True, blank=True)
    collected_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    days_late = models.IntegerField(default=0)
    bounced_check = models.BooleanField(default=False)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_collection"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_collection_org_source_id")
        ]
        indexes = [models.Index(fields=["organization", "invoice"])]


class Complaint(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="complaints")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="complaints")
    product_family = models.CharField(max_length=64, blank=True)
    title = models.CharField(max_length=255, blank=True)
    text = models.TextField(blank=True)
    hembaft_reference = models.CharField(max_length=64, blank=True)
    severity = models.CharField(max_length=16, blank=True)
    source_type = models.CharField(max_length=32, blank=True)
    reported_at = models.DateField(null=True, blank=True)
    available_at = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=32, blank=True)
    resolved_at = models.DateField(null=True, blank=True)
    resolution_available_at = models.DateField(null=True, blank=True)
    resolution_text = models.TextField(blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_complaint"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_complaint_org_source_id")
        ]
        indexes = [models.Index(fields=["organization", "customer"])]


class ComplaintSalesLineLink(TenantScopedModel):
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="sales_line_links")
    sales_line = models.ForeignKey(SalesLine, on_delete=models.PROTECT, related_name="complaint_links")
    invoice_number = models.CharField(max_length=64, blank=True)
    customer_source_id = models.CharField(max_length=64, blank=True)
    product_source_id = models.CharField(max_length=64, blank=True)
    hembaft_id = models.BigIntegerField(null=True, blank=True)
    lot_id = models.CharField(max_length=64, blank=True)
    hembaft_lot_key = models.CharField(max_length=64, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    quantity = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    returned_qty = models.DecimalField(max_digits=18, decimal_places=4, default=0)
    complaint_result = models.CharField(max_length=32, blank=True)
    link_available_at = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "datapipeline_complaintsaleslinelink"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "complaint", "sales_line"], name="uniq_complaint_link_org_pair"
            )
        ]


class CrmInteraction(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    record_version = models.IntegerField(default=1)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="crm_interactions")
    product = models.ForeignKey(
        Product, on_delete=models.SET_NULL, related_name="crm_interactions", null=True, blank=True
    )
    event_time = models.DateTimeField(null=True, blank=True)
    available_at = models.DateField(null=True, blank=True)
    source_updated_at = models.DateTimeField(null=True, blank=True)
    channel = models.CharField(max_length=64, blank=True)
    interaction_type = models.CharField(max_length=64, blank=True)
    summary_text = models.TextField(blank=True)
    next_action = models.CharField(max_length=64, blank=True)
    record_status = models.CharField(max_length=32, blank=True)
    source_system = models.CharField(max_length=32, blank=True)
    sales_rep_id = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_crminteraction"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_crminteraction_org_source_id")
        ]
        indexes = [models.Index(fields=["organization", "customer"])]


class DevelopmentRequest(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="development_requests")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="development_requests")
    requested_at = models.DateField(null=True, blank=True)
    available_at = models.DateField(null=True, blank=True)
    request_type = models.CharField(max_length=64, blank=True)
    requirement_text = models.TextField(blank=True)
    priority = models.CharField(max_length=16, blank=True)
    decision_at = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=32, blank=True)
    outcome_text = models.TextField(blank=True)
    owner_unit = models.CharField(max_length=64, blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_developmentrequest"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_devrequest_org_source_id")
        ]


class LotQuality(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    sales_line = models.ForeignKey(SalesLine, on_delete=models.PROTECT, related_name="quality_records")
    lot_id = models.CharField(max_length=64, blank=True)
    hembaft_id = models.BigIntegerField(null=True, blank=True)
    hembaft_lot = models.ForeignKey(
        HembaftLot, on_delete=models.SET_NULL, related_name="quality_records", null=True, blank=True
    )
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="quality_records")
    production_date = models.DateField(null=True, blank=True)
    measured_at = models.DateField(null=True, blank=True)
    available_at = models.DateField(null=True, blank=True)
    tensile_strength_cn_dtex = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    elongation_pct = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    evenness_cv_pct = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    oil_pickup_pct = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    sample_count = models.IntegerField(null=True, blank=True)
    lab_result = models.CharField(max_length=16, blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_lotquality"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_lotquality_org_source_id")
        ]


class Offer(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="offers")
    offer_date = models.DateField(null=True, blank=True)
    available_at = models.DateField(null=True, blank=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="offers")
    product_family = models.CharField(max_length=64, blank=True)
    base_price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    offered_price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    discount_pct = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    offer_type = models.CharField(max_length=32, blank=True)
    validity_days = models.IntegerField(null=True, blank=True)
    offer_reason = models.CharField(max_length=64, blank=True)
    result = models.CharField(max_length=32, blank=True)
    decision_at = models.DateField(null=True, blank=True)
    decision_available_at = models.DateField(null=True, blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_offer"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_offer_org_source_id")
        ]


class WalletShare(TenantScopedModel):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="wallet_shares")
    month_key = models.CharField(max_length=16)
    available_at = models.DateField(null=True, blank=True)
    estimated_total_purchase = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    nafis_purchase = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    main_competitor = models.CharField(max_length=64, blank=True)
    estimate_source = models.CharField(max_length=64, blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_walletshare"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "customer", "month_key"], name="uniq_walletshare_org_customer_month"
            )
        ]


class MarketSignal(TenantScopedModel):
    source_id = models.CharField(max_length=64, db_index=True)
    report_date = models.DateField(null=True, blank=True)
    available_at = models.DateField(null=True, blank=True)
    product_market = models.CharField(max_length=64, blank=True)
    customer = models.ForeignKey(
        Customer, on_delete=models.SET_NULL, related_name="market_signals", null=True, blank=True
    )
    competitor = models.CharField(max_length=64, blank=True)
    customer_signal = models.CharField(max_length=64, blank=True)
    price_index = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    demand_change = models.CharField(max_length=16, blank=True)
    market_trend = models.CharField(max_length=32, blank=True)
    analysis = models.TextField(blank=True)
    source_system = models.CharField(max_length=32, blank=True)

    class Meta:
        db_table = "datapipeline_marketsignal"
        constraints = [
            models.UniqueConstraint(fields=["organization", "source_id"], name="uniq_marketsignal_org_source_id")
        ]
