from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import ChatSessionViewSet, send_message

router = DefaultRouter()
router.register("sessions", ChatSessionViewSet, basename="chatsession")

app_name = "assistant"
urlpatterns = [path("send/", send_message, name="send")] + router.urls
