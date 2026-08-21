from rest_framework.permissions import BasePermission


class IsOrgAdmin(BasePermission):
    """Org admins can create/edit pipelines and rules (section 2)."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "org_admin")


class IsOrgMember(BasePermission):
    """Any authenticated org_admin or org_user — the ordinary tenant surface."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in ("org_admin", "org_user")
            and request.user.organization_id is not None
        )


class IsPlatformAdmin(BasePermission):
    """
    Internal-only role, not exposed to customers. Gates the single
    cross-org support endpoint that uses the BYPASSRLS 'platform' DB
    connection — every request through it is audit-logged.
    """

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "platform_admin")
