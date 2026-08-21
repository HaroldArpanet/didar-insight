from django.db import connection, transaction
from rest_framework.authtoken.models import Token


def _resolve_user(request):
    """
    Resolve the acting user before the view runs. SessionAuthentication users
    are already on request.user (AuthenticationMiddleware runs before this
    middleware). TokenAuthentication users are NOT resolved yet at this point
    in the Django middleware chain — DRF only does that inside the view's
    dispatch(), which happens *inside* the transaction this middleware opens.
    So for token auth we resolve the token here too, deliberately duplicating
    a single indexed lookup DRF will also do, purely to know which org's
    session variable to set before any queryset runs.
    """
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user

    auth_header = request.META.get("HTTP_AUTHORIZATION", "")
    if auth_header.startswith("Token "):
        key = auth_header.split(" ", 1)[1].strip()
        token = Token.objects.select_related("user").filter(key=key).first()
        if token:
            return token.user
    return None


class TenantScopeMiddleware:
    """
    Opens one transaction per request on the 'default' (RLS-enforced) DB
    connection and sets `app.current_org_id` via SET LOCAL for the duration
    of that transaction, from the acting user's organization.

    This is the sole place org scoping is established — every queryset in
    every view runs inside this transaction and is therefore subject to the
    Postgres RLS policy on `organization_id`, independent of whether the
    application code remembered to filter by org. See
    docs/architecture/tenancy.md for the isolation test that proves this.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = _resolve_user(request)
        org_id = None
        if user is not None and getattr(user, "role", None) != "platform_admin":
            org_id = getattr(user, "organization_id", None)

        with transaction.atomic(using="default"):
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('app.current_org_id', %s, true)",
                    [str(org_id) if org_id else ""],
                )
            response = self.get_response(request)
        return response
