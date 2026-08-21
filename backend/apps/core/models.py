import uuid

from django.db import models


class TenantScopedModel(models.Model):
    """
    Abstract base for every business-data table in the platform.

    `organization` is non-nullable by design (section 2 of the master build
    spec): a row with no tenant is not a valid row anywhere in this system.
    Every concrete subclass gets a matching Postgres Row-Level Security
    policy applied via `apps.core.rls.rls_migration_operations` in that app's
    migrations — see docs/architecture/tenancy.md for why RLS (not just
    ORM-level filtering) is the actual isolation boundary.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "tenancy.Organization", on_delete=models.CASCADE, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditLogEntry(models.Model):
    """
    Append-only record of sensitive/cross-cutting actions: platform_admin
    cross-org access, pipeline/rule approvals, LLM-authored code being
    accepted into production. Deliberately NOT tenant-scoped in the RLS
    sense (platform_admin actions may have no single organization), so it
    lives outside TenantScopedModel and is written via the 'default' or
    'platform' connection depending on actor.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor_user_id = models.UUIDField(null=True, blank=True)
    actor_email = models.CharField(max_length=255, blank=True)
    organization_id = models.UUIDField(null=True, blank=True)
    action = models.CharField(max_length=100)
    object_type = models.CharField(max_length=100, blank=True)
    object_id = models.CharField(max_length=100, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    request_path = models.CharField(max_length=500, blank=True)
    request_method = models.CharField(max_length=10, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["action", "-created_at"]),
            models.Index(fields=["organization_id", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.action} by {self.actor_email or self.actor_user_id} @ {self.created_at}"
