from rest_framework import viewsets

from apps.tenancy.permissions import IsOrgMember


class OrgScopedModelViewSet(viewsets.ModelViewSet):
    """
    Base viewset for ordinary tenant-scoped resources. Postgres RLS (see
    apps.core.rls) is the real isolation boundary — this queryset filter is
    defense-in-depth / correct list-endpoint scoping, not the security
    control itself. `perform_create` auto-stamps the caller's organization
    so client code never has to (and can't spoof) it.
    """

    permission_classes = [IsOrgMember]

    def get_queryset(self):
        qs = super().get_queryset()
        return qs.filter(organization_id=self.request.user.organization_id)

    def perform_create(self, serializer):
        serializer.save(organization_id=self.request.user.organization_id)
