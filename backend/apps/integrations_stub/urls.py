from django.urls import path

from .views import list_integrations

app_name = "integrations_stub"
urlpatterns = [path("", list_integrations, name="list")]
