from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.viewsets import ReadOnlyModelViewSet

from apps.tenancy.permissions import IsOrgMember

from .models import ChatMessage, ChatSession
from .serializers import ChatSendSerializer, ChatSessionSerializer
from .service import run_chat_turn


class ChatSessionViewSet(ReadOnlyModelViewSet):
    serializer_class = ChatSessionSerializer
    permission_classes = [IsOrgMember]

    def get_queryset(self):
        return ChatSession.objects.filter(organization_id=self.request.user.organization_id, user=self.request.user)


@api_view(["POST"])
@permission_classes([IsOrgMember])
def send_message(request):
    serializer = ChatSendSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    org = request.user.organization

    session_id = serializer.validated_data.get("session")
    if session_id:
        session = ChatSession.objects.get(id=session_id, organization=org, user=request.user)
    else:
        session = ChatSession.objects.create(organization=org, user=request.user, title=serializer.validated_data["message"][:60])

    history = [
        {"role": m.role, "content": m.content} for m in session.messages.order_by("created_at") if m.role in ("user", "assistant")
    ]

    ChatMessage.objects.create(organization=org, session=session, role="user", content=serializer.validated_data["message"])

    result = run_chat_turn(organization=org, history=history, user_message=serializer.validated_data["message"])

    ChatMessage.objects.create(
        organization=org, session=session, role="assistant", content=result["reply"], tool_calls=result["tool_trace"],
    )
    session.last_message_at = timezone.now()
    session.save(update_fields=["last_message_at"])

    return Response({"session": str(session.id), "reply": result["reply"], "tool_trace": result["tool_trace"]})
