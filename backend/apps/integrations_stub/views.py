from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.tenancy.permissions import IsOrgMember

INTEGRATIONS = [
    {
        "key": "nexacall",
        "name_fa": "نکسا‌کال",
        "status": "coming_soon",
        "tooltip_fa": "با فعال‌سازی این بخش، اقدام پیشنهادی می‌تواند به‌صورت خودکار به‌عنوان تماس فروش در نکسا‌کال ثبت شود.",
    },
    {
        "key": "rayanacrm",
        "name_fa": "رایانا‌سی‌آرام",
        "status": "coming_soon",
        "tooltip_fa": "با فعال‌سازی این بخش، اقدام پیشنهادی می‌تواند به‌صورت خودکار در رایانا‌سی‌آرام به‌عنوان وظیفه فروش ایجاد شود.",
    },
]


@api_view(["GET"])
@permission_classes([IsOrgMember])
def list_integrations(request):
    return Response(INTEGRATIONS)
