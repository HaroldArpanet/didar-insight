"""
Idempotent seed: creates the golden reference organization (whose pipeline
and rule set are Claude-authored, see docs/architecture/intelligence.md), a
second demo organization purely to make cross-tenant isolation visible in
the panel/demo, and one platform_admin account.

Demo credentials are intentionally simple and printed to stdout — this is a
local/demo seed, not a production user-provisioning flow. Real deployments
must change these before going anywhere near real customer data.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.tenancy.models import Organization, Role, User

DEMO_PASSWORD = "DidarDemo2026!"


class Command(BaseCommand):
    help = "Seed the reference organization, a second demo org, and demo accounts."

    @transaction.atomic
    def handle(self, *args, **options):
        reference_org, created = Organization.objects.get_or_create(
            slug="nafis-nakh-reference",
            defaults={"name": "نفیس نخ (سازمان مرجع)", "is_reference_org": True},
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f"Created reference org: {reference_org.name}"))

        demo_org, created = Organization.objects.get_or_create(
            slug="demo-second-tenant",
            defaults={"name": "سازمان نمایشی دوم (ایزوله‌سازی)", "is_reference_org": False},
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f"Created second demo org: {demo_org.name}"))

        accounts = [
            ("ref_admin", "ref_admin@example.com", Role.ORG_ADMIN, reference_org),
            ("ref_user", "ref_user@example.com", Role.ORG_USER, reference_org),
            ("demo2_admin", "demo2_admin@example.com", Role.ORG_ADMIN, demo_org),
            ("demo2_user", "demo2_user@example.com", Role.ORG_USER, demo_org),
        ]
        for username, email, role, org in accounts:
            if User.objects.filter(username=username).exists():
                continue
            user = User(username=username, email=email, role=role, organization=org)
            user.set_password(DEMO_PASSWORD)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Created user {username} ({role}) in {org.name}"))

        if not User.objects.filter(username="platform_admin").exists():
            pa = User(
                username="platform_admin",
                email="platform_admin@example.com",
                role=Role.PLATFORM_ADMIN,
                organization=None,
                is_superuser=True,
            )
            pa.set_password(DEMO_PASSWORD)
            pa.save()
            self.stdout.write(self.style.SUCCESS("Created platform_admin account"))

        self.stdout.write(self.style.WARNING(f"Demo password for all seeded accounts: {DEMO_PASSWORD}"))
