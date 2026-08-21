import logging

from celery import shared_task
from django.db import connection

from apps.datapipeline.services import execution
from apps.tenancy.models import Organization

logger = logging.getLogger("apps.datapipeline.tasks")


def _set_org_context(organization_id):
    """
    Celery workers don't go through TenantScopeMiddleware — they must set the
    RLS session variable themselves before touching tenant tables. Uses
    is_local=false (session-scoped, not SET LOCAL) because Celery tasks are
    not wrapped in a transaction the way requests are; every task call sets
    it explicitly before doing any query, so a worker reused for a different
    org on the next task always overwrites it first.
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('app.current_org_id', %s, false)", [str(organization_id)])


@shared_task(bind=True, max_retries=0)
def create_pipeline_from_sample_task(self, organization_id, target_domain, sample_file_path, username):
    _set_org_context(organization_id)
    organization = Organization.objects.get(id=organization_id)
    version = execution.create_pipeline_from_sample(
        organization=organization, target_domain=target_domain, sample_file_path=sample_file_path, username=username,
    )
    return str(version.id)


@shared_task(bind=True, max_retries=0)
def run_import_task(self, organization_id, pipeline_id, uploaded_file_path, username):
    _set_org_context(organization_id)
    organization = Organization.objects.get(id=organization_id)
    from apps.datapipeline.models import Pipeline

    pipeline = Pipeline.objects.get(id=pipeline_id, organization=organization)
    run = execution.run_import(
        organization=organization, pipeline=pipeline, uploaded_file_path=uploaded_file_path, username=username,
    )
    return str(run.id)
