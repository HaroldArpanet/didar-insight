from django.db import models

from apps.core.models import TenantScopedModel


class ChatSession(TenantScopedModel):
    user = models.ForeignKey("tenancy.User", on_delete=models.CASCADE, related_name="chat_sessions")
    title = models.CharField(max_length=200, blank=True)
    last_message_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "assistant_chatsession"
        ordering = ["-last_message_at", "-created_at"]


class ChatMessage(TenantScopedModel):
    class Role(models.TextChoices):
        USER = "user", "کاربر"
        ASSISTANT = "assistant", "دستیار"
        TOOL = "tool", "ابزار"

    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=16, choices=Role.choices)
    content = models.TextField(blank=True)
    tool_calls = models.JSONField(default=list, blank=True)
    tool_name = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = "assistant_chatmessage"
        ordering = ["created_at"]
