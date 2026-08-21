import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class Organization(models.Model):
    """
    A tenant. Every business-data row in the system belongs to exactly one
    of these (apps.core.models.TenantScopedModel.organization). Not itself
    RLS-scoped — the org table has to be readable to resolve which policy
    applies in the first place.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    is_reference_org = models.BooleanField(
        default=False,
        help_text="The single golden/demo organization whose pipeline and rule set were "
        "hand-authored by Claude as the reference implementation (see docs/architecture/intelligence.md). "
        "Every other organization gets its pipelines/rules authored dynamically by the runtime LLM provider.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Role(models.TextChoices):
    ORG_ADMIN = "org_admin", "Org Admin"
    ORG_USER = "org_user", "Org User"
    PLATFORM_ADMIN = "platform_admin", "Platform Admin"


class User(AbstractUser):
    """
    Custom user model. Every user belongs to exactly one organization (v1
    simplification — no cross-org users, see docs/architecture/tenancy.md),
    except platform_admin accounts which are internal-only and organization
    is null for them.

    Deliberately NOT RLS-protected like TenantScopedModel subclasses: login
    has to look a user up by username BEFORE their organization is known
    (that lookup is what establishes it), so this table can't sit behind a
    policy keyed on the session's current_org_id without breaking auth
    itself — a chicken-and-egg problem the tenant/business-data tables don't
    have. The mitigation is that no endpoint ever lists users unscoped;
    every user-facing query filters by request.user.organization_id in
    application code. See docs/architecture/tenancy.md "known limitations".
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="users", null=True, blank=True
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.ORG_USER)
    email = models.EmailField(unique=True)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["email"]

    def save(self, *args, **kwargs):
        if self.role != Role.PLATFORM_ADMIN and self.organization_id is None:
            raise ValueError("Non-platform_admin users must belong to an organization.")
        if self.role == Role.PLATFORM_ADMIN:
            self.is_staff = True
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.username} ({self.role})"
