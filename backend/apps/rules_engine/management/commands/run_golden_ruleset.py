from django.core.management.base import BaseCommand, CommandError

from apps.core.rls import set_session_org_context
from apps.datapipeline.models import PipelineRun
from apps.rules_engine.engine import run_golden_rule_set
from apps.rules_engine.models import RuleRun, RuleSetVersion
from apps.tenancy.models import Organization


class Command(BaseCommand):
    help = "Run the golden rule set against the reference organization's loaded pipeline data."

    def add_arguments(self, parser):
        parser.add_argument("--org-slug", default="nafis-nakh-reference")
        parser.add_argument("--limit", type=int, default=None)
        parser.add_argument("--skip-llm", action="store_true", help="Use deterministic fallback explanations, skip live DeepSeek/OpenRouter calls.")

    def handle(self, *args, **options):
        try:
            organization = Organization.objects.get(slug=options["org_slug"])
        except Organization.DoesNotExist as exc:
            raise CommandError("Reference organization not found.") from exc

        set_session_org_context(organization.id)

        version = RuleSetVersion.objects.filter(organization=organization, status=RuleSetVersion.Status.APPROVED).order_by("-version_number").first()
        if version is None:
            raise CommandError("No approved rule set version — run setup_golden_ruleset first.")

        pipeline_run = PipelineRun.objects.filter(organization=organization, status=PipelineRun.Status.SUCCEEDED).order_by("-created_at").first()
        if pipeline_run is None:
            raise CommandError("No successful pipeline run — run load_golden_dataset first.")

        run = RuleRun.objects.create(organization=organization, rule_set_version=version, triggered_by_username="system")
        run.pipeline_runs.add(pipeline_run)

        self.stdout.write(f"Running golden rule set (limit={options['limit']}, skip_llm={options['skip_llm']}) ...")
        run_golden_rule_set(run=run, limit=options["limit"], skip_llm=options["skip_llm"])
        run.refresh_from_db()
        self.stdout.write(self.style.SUCCESS(f"Done: {run.summary}"))
