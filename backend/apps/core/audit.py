"""
Explicit audit-log helper. Called from the specific sensitive call sites that
the master spec requires to be audit-logged: platform_admin cross-org access
(apps.tenancy), pipeline/rule approvals (apps.datapipeline, apps.rules_engine).

Deliberately NOT a blanket request-logging middleware — logging every request
would bury the sensitive events the audit trail exists to make findable.
"""
from apps.core.models import AuditLogEntry


def log_action(*, request=None, actor=None, action: str, organization_id=None,
                object_type: str = "", object_id: str = "", detail: dict | None = None) -> AuditLogEntry:
    user = actor or (getattr(request, "user", None) if request else None)
    return AuditLogEntry.objects.create(
        actor_user_id=getattr(user, "id", None) if user and getattr(user, "is_authenticated", False) else None,
        actor_email=getattr(user, "email", "") if user and getattr(user, "is_authenticated", False) else "",
        organization_id=organization_id,
        action=action,
        object_type=object_type,
        object_id=str(object_id) if object_id else "",
        detail=detail or {},
        request_path=getattr(request, "path", "") if request else "",
        request_method=getattr(request, "method", "") if request else "",
    )
