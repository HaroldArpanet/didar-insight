from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import log_action

from .models import Organization, User
from .permissions import IsPlatformAdmin
from .serializers import LoginSerializer, OrganizationSerializer, UserSerializer


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = authenticate(
        request,
        username=serializer.validated_data["username"],
        password=serializer.validated_data["password"],
    )
    if user is None:
        return Response({"detail": "نام کاربری یا رمز عبور نادرست است."}, status=status.HTTP_401_UNAUTHORIZED)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": UserSerializer(user).data})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_view(request):
    return Response(UserSerializer(request.user).data)


class PlatformAdminOrgLookupView(APIView):
    """
    Internal-only cross-org lookup for support/debugging. Uses the BYPASSRLS
    'platform' DB connection explicitly — this is the ONE place in the
    codebase that is allowed to. Every call is audit-logged. Never routed
    through the ordinary org-scoped API surface or exposed to customers.
    """

    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        orgs = list(Organization.objects.using("platform").order_by("name").values(
            "id", "name", "slug", "is_reference_org", "created_at"
        ))
        log_action(
            request=request,
            action="platform_admin.list_organizations",
            detail={"count": len(orgs)},
        )
        return Response(orgs)
