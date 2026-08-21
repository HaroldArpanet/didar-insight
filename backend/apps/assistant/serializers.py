from rest_framework import serializers

from .models import ChatMessage, ChatSession


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ["id", "role", "content", "tool_calls", "tool_name", "created_at"]
        read_only_fields = fields


class ChatSessionSerializer(serializers.ModelSerializer):
    messages = ChatMessageSerializer(many=True, read_only=True)

    class Meta:
        model = ChatSession
        fields = ["id", "title", "last_message_at", "created_at", "messages"]
        read_only_fields = fields


class ChatSendSerializer(serializers.Serializer):
    session = serializers.UUIDField(required=False, allow_null=True)
    message = serializers.CharField()
