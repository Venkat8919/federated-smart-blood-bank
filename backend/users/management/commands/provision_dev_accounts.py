"""
Development-only management command to provision the 4 test accounts referenced
on LoginPage.jsx.

Strict guardrails:
- Refuses to execute unless Django DEBUG=True (never runs in production).
- Never resets, modifies, or deletes existing user/facility records.
- Never overwrites passwords of existing accounts.
- Completely separate from seed_demo_data and normal login.
"""

import os
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from common.models import UserRole
from hospitals.models import BloodBank, Hospital
from users.models import CustomUser

DEV_ACCOUNTS = [
    {
        "username": "admin_system",
        "email": "system.admin@smartbloodbank.org",
        "first_name": "System",
        "last_name": "Administrator",
        "role": UserRole.SYSTEM_ADMIN,
        "facility": None,
        "is_staff": True,
        "is_superuser": True,
    },
    {
        "username": "admin_apex",
        "email": "director.apex@smartbloodbank.org",
        "first_name": "Apex",
        "last_name": "Director",
        "role": UserRole.BANK_ADMIN,
        "facility": "bank",
        "is_staff": False,
        "is_superuser": False,
    },
    {
        "username": "tech_vikram",
        "email": "vikram.lab@smartbloodbank.org",
        "first_name": "Vikram",
        "last_name": "Technician",
        "role": UserRole.BANK_STAFF,
        "facility": "bank",
        "is_staff": False,
        "is_superuser": False,
    },
    {
        "username": "nurse_priya",
        "email": "priya.icu@victoriahospital.org",
        "first_name": "Priya",
        "last_name": "Nurse",
        "role": UserRole.HOSPITAL_STAFF,
        "facility": "hospital",
        "is_staff": False,
        "is_superuser": False,
    },
]


class Command(BaseCommand):
    help = "Create missing development-only autofill test accounts (DEBUG=True only)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                "Refusing to provision development accounts while DEBUG=False."
            )

        dev_password = os.getenv("DEV_ACCOUNT_PASSWORD", "Password@123!")

        apex_bank, _ = BloodBank.objects.get_or_create(
            license_number="BB-APEX-03",
            defaults={
                "name": "Apex Regional Transfusion Center",
                "contact_email": "ops.apex@smartbloodbank.org",
                "contact_phone": "+91-80-5550-0301",
                "address_line": "100 Medical Enclave",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560001",
                "latitude": "12.971600",
                "longitude": "77.594600",
                "is_active": True,
            },
        )

        victoria_hosp, _ = Hospital.objects.get_or_create(
            license_number="HOSP-VICTORIA-01",
            defaults={
                "name": "Victoria General Hospital",
                "trauma_level": 1,
                "contact_phone": "+91-80-5550-0401",
                "address_line": "200 Hospital Road, Bengaluru, Karnataka 560002",
                "latitude": "12.963400",
                "longitude": "77.573600",
                "is_active": True,
            },
        )

        created_count = 0
        skipped_count = 0

        for spec in DEV_ACCOUNTS:
            existing = CustomUser.objects.filter(username__iexact=spec["username"]).first()
            if existing is not None:
                skipped_count += 1
                self.stdout.write(
                    f"  [EXISTS] {existing.username} (role={existing.role}, active={existing.is_active}) — unchanged."
                )
                continue

            bank = apex_bank if spec["facility"] == "bank" else None
            hosp = victoria_hosp if spec["facility"] == "hospital" else None

            user = CustomUser.objects.create_user(
                username=spec["username"],
                email=spec["email"],
                password=dev_password,
                first_name=spec["first_name"],
                last_name=spec["last_name"],
                role=spec["role"],
                blood_bank=bank,
                hospital=hosp,
                is_active=True,
                is_verified=True,
                is_staff=spec["is_staff"],
                is_superuser=spec["is_superuser"],
            )
            created_count += 1
            self.stdout.write(
                self.style.SUCCESS(
                    f"  [CREATED] {user.username} (role={user.role}, active={user.is_active})"
                )
            )

        self.stdout.write(
            f"\nDone. Created: {created_count}, Already existed (unchanged): {skipped_count}."
        )
        self.stdout.write(
            "Development login password: DEV_ACCOUNT_PASSWORD env var (default: Password@123!)."
        )
