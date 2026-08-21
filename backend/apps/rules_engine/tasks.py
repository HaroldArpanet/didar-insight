import logging

from celery import shared_task
from django.db import connection

logger = logging.getLogger("apps.rules_engine.tasks")


def _set_org_context(organization_id):
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('app.current_org_id', %s, false)", [str(organization_id)])


@shared_task(bind=True, max_retries=0)
def run_rule_run_task(self, organization_id, run_id, limit=None, skip_llm=False):
    _set_org_context(organization_id)
    from apps.rules_engine.engine import run_golden_rule_set
    from apps.rules_engine.models import RuleRun

    run = RuleRun.objects.get(id=run_id, organization_id=organization_id)
    run_golden_rule_set(run=run, limit=limit, skip_llm=skip_llm)
    return str(run.id)
