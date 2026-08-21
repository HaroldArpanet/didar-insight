from django.urls import path

from . import views

app_name = "tenancy"

urlpatterns = [
    path("auth/login/", views.login_view, name="login"),
    path("auth/logout/", views.logout_view, name="logout"),
    path("auth/me/", views.me_view, name="me"),
    path("platform-admin/organizations/", views.PlatformAdminOrgLookupView.as_view(), name="platform-admin-orgs"),
]
