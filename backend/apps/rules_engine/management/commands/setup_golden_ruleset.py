from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.core.rls import set_session_org_context
from apps.rules_engine.models import RuleSet, RuleSetVersion
from apps.tenancy.models import Organization

GRAPH_DEFINITION = {
    "nodes": [
        {"id": "input_pipeline", "type": "input", "label_fa": "داده‌های ورودی خط پردازش مرجع"},
        {"id": "calc_rfm", "type": "calculation", "function": "calc_rfm", "label_fa": "محاسبه RFM"},
        {"id": "calc_real_margin", "type": "calculation", "function": "calc_real_margin", "label_fa": "حاشیه سود واقعی"},
        {"id": "calc_wallet_headroom", "type": "calculation", "function": "calc_wallet_headroom", "label_fa": "ظرفیت باقیمانده سبد"},
        {"id": "calc_complaint_severity", "type": "calculation", "function": "calc_complaint_severity", "label_fa": "شدت شکایات"},
        {"id": "categorize", "type": "calculation", "function": "categorize", "label_fa": "دسته‌بندی GROW/PROTECT/FIX/REDUCE"},
        {"id": "decision_explain", "type": "decision", "label_fa": "توضیح تصمیم (LLM)"},
        {"id": "output_record", "type": "output", "label_fa": "ثبت تصمیم نهایی"},
    ],
    "edges": [
        {"from": "input_pipeline", "to": "calc_rfm"},
        {"from": "input_pipeline", "to": "calc_real_margin"},
        {"from": "input_pipeline", "to": "calc_wallet_headroom"},
        {"from": "input_pipeline", "to": "calc_complaint_severity"},
        {"from": "calc_rfm", "to": "categorize"},
        {"from": "calc_real_margin", "to": "categorize"},
        {"from": "calc_wallet_headroom", "to": "categorize"},
        {"from": "calc_complaint_severity", "to": "categorize"},
        {"from": "categorize", "to": "decision_explain"},
        {"from": "decision_explain", "to": "output_record"},
    ],
}


class Command(BaseCommand):
    help = "Create the golden (Claude-authored) rule set for the reference organization."

    def add_arguments(self, parser):
        parser.add_argument("--org-slug", default="nafis-nakh-reference")

    def handle(self, *args, **options):
        try:
            organization = Organization.objects.get(slug=options["org_slug"])
        except Organization.DoesNotExist as exc:
            raise CommandError("Reference organization not found — run seed_reference_org first.") from exc

        set_session_org_context(organization.id)

        rule_set, created = RuleSet.objects.get_or_create(
            organization=organization, name="موتور تصمیم مرجع — RFM، حاشیه سود واقعی، GROW/PROTECT/FIX/REDUCE",
            defaults={"description": "قانون تصمیم مرجع طبق برنامه کارگاه، به‌صورت دستی توسط Claude نوشته و روی داده واقعی آزمایش شده.", "created_by_username": "system"},
        )
        if RuleSetVersion.objects.filter(rule_set=rule_set).exists():
            self.stdout.write(self.style.WARNING("Golden rule set version already exists — skipping (idempotent)."))
            return

        RuleSetVersion.objects.create(
            organization=organization, rule_set=rule_set, version_number=1,
            graph_definition=GRAPH_DEFINITION,
            calculation_node_code={
                "calc_rfm": "apps/rules_engine/golden/calculations.py::calc_rfm",
                "calc_real_margin": "apps/rules_engine/golden/calculations.py::calc_real_margin",
                "calc_wallet_headroom": "apps/rules_engine/golden/calculations.py::calc_wallet_headroom",
                "calc_complaint_severity": "apps/rules_engine/golden/calculations.py::calc_complaint_severity",
                "categorize": "apps/rules_engine/golden/categorize.py::categorize",
            },
            prompt_used=(
                "Reference implementation authored directly (not via a live API call) from the workshop "
                "brief's RFM / real margin / wallet headroom / complaint linkage / GROW-PROTECT-FIX-REDUCE "
                "specification, applied to DATASET.xlsx's actual schema. See docs/architecture/rules_engine.md."
            ),
            model_used="claude-sonnet-4-5 (session-authored)",
            authored_by=RuleSetVersion.AuthoredBy.CLAUDE_REFERENCE,
            status=RuleSetVersion.Status.APPROVED,
            approved_by_username="system", approved_at=timezone.now(),
        )
        self.stdout.write(self.style.SUCCESS(f"Golden rule set created for {organization.name}."))
