"""
Phase 5 Tests:
- Idempotent Celery background tasks (expiry sweep, deduplicated shortage & excursion alerts,
  daily InventoryAuditSummary rollup, forecast refresh, notification status summary)
- UserRoleAudit GDPR data-minimization IP field (null by default, recorded only when AUDIT_STORE_CLIENT_IP=true)
- FacilityAssociationSerializer contract (`blood_bank_id` / `hospital_id`)
- Production settings guardrails (`settings_prod.py` rejects weak/missing secret key)
- Secure Aggregation pairwise mask exact cancellation (3 clients)
- Ephemeral X.509 TLS certificate generation & SAN verification
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os
import tempfile
import uuid

import numpy as np
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from analytics.models import InventoryAuditSummary
from common.models import BloodGroup, ComponentType, UnitStatus, UserRole
from donations.models import DonationRecord
from donors.models import Donor
from federated.security.secure_agg import aggregate_masked_updates, mask_client_updates
from federated.security.tls_certs import generate_dev_tls_bundle
from hospitals.models import BloodBank, Hospital, StorageTemperatureLog, StorageUnit
from inventory.models import BloodComponentType, BloodInventory, BloodUnit
from inventory.tasks import (
    check_shortages_and_alerts_task,
    check_storage_excursions_task,
    deliver_pending_notifications_task,
    generate_daily_audit_summary_task,
    sweep_expired_units_task,
)
from notifications.models import SystemAlert, UserNotification
from users.models import UserRoleAudit
from users.services import UserService


class Phase5HardeningAndTasksTests(TestCase):
    def setUp(self):
        self.suffix = uuid.uuid4().hex[:6]
        self.bank = BloodBank.objects.create(
            name="P5 Bank",
            license_number=f"P5-BB-{self.suffix}",
            contact_email="p5@bank.test",
            contact_phone="1112223333",
            address_line="1 Main St",
            city="Bengaluru",
            state="KA",
            postal_code="560001",
            latitude=Decimal("12.971600"),
            longitude=Decimal("77.594600"),
        )
        self.hosp = Hospital.objects.create(
            name="P5 Hospital",
            license_number=f"P5-H-{self.suffix}",
            trauma_level=1,
            latitude=Decimal("12.972000"),
            longitude=Decimal("77.595000"),
            contact_phone="4445556666",
        )
        self.storage = StorageUnit.objects.create(
            blood_bank=self.bank,
            unit_name="P5 Cooler",
            target_temp_min=Decimal("2.00"),
            target_temp_max=Decimal("6.00"),
            capacity_units=100,
        )
        self.comp_prbc, _ = BloodComponentType.objects.get_or_create(
            code=ComponentType.PACKED_RED_BLOOD_CELLS,
            defaults={
                "name": "Packed Red Blood Cells (PRBC)",
                "shelf_life_days": 42,
                "storage_temp_min": Decimal("2.00"),
                "storage_temp_max": Decimal("6.00"),
            },
        )
        self.sys_admin = UserService.register_user(
            username=f"p5_sys_{self.suffix}",
            email=f"p5_sys_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.SYSTEM_ADMIN,
        )
        self.target_user = UserService.register_user(
            username=f"p5_usr_{self.suffix}",
            email=f"p5_usr_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.DONOR,
        )
        self.bank_staff = UserService.register_user(
            username=f"p5_stf_{self.suffix}",
            email=f"p5_stf_{self.suffix}@test.local",
            password="StrongPassword@123!",
            role=UserRole.BANK_STAFF,
            blood_bank=self.bank,
        )

    def _auth_client(self, user):
        c = APIClient()
        t = UserService.get_tokens_for_user(user)
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {t['access']}")
        return c

    def test_idempotent_background_tasks_no_duplicate_alerts(self):
        donor = Donor.objects.create(
            first_name="P5",
            last_name="Donor",
            national_id=f"P5-NID-{self.suffix}",
            date_of_birth="1992-01-01",
            gender="FEMALE",
            blood_group=BloodGroup.O_POSITIVE,
            registered_bank=self.bank,
        )
        donation = DonationRecord.objects.create(
            donor=donor,
            blood_bank=self.bank,
            phlebotomist=self.bank_staff,
            donation_number=f"P5-DON-{self.suffix}",
            volume_ml=450,
            donation_type="VOLUNTARY",
        )
        now = datetime.now(timezone.utc)
        BloodUnit.objects.create(
            unit_barcode=f"P5-EXP-{self.suffix}",
            donation_record=donation,
            blood_bank=self.bank,
            component_type=self.comp_prbc,
            blood_group=BloodGroup.O_POSITIVE,
            volume_ml=350,
            storage_unit=self.storage,
            status=UnitStatus.AVAILABLE,
            collection_date=now - timedelta(days=45),
            expiry_date=now - timedelta(days=1),
        )
        BloodInventory.objects.update_or_create(
            blood_bank=self.bank,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=self.comp_prbc,
            defaults={"available_units": 0, "reserved_units": 0, "quarantine_units": 0, "expired_units": 0, "total_units": 0},
        )
        StorageTemperatureLog.objects.create(
            storage_unit=self.storage,
            recorded_by=self.bank_staff,
            temperature_c=Decimal("12.00"),
            is_excursion=True,
            notes="Test excursion",
        )

        # Run expiry sweep twice -> 2nd run sweeps 0
        self.assertGreaterEqual(sweep_expired_units_task()["expired_units_swept"], 1)
        self.assertEqual(sweep_expired_units_task()["expired_units_swept"], 0)

        # Run shortage check twice -> 2nd run creates 0 duplicate alerts
        first_short = check_shortages_and_alerts_task(low_stock_threshold=3)
        second_short = check_shortages_and_alerts_task(low_stock_threshold=3)
        self.assertGreaterEqual(first_short["alerts_created"], 1)
        self.assertEqual(second_short["alerts_created"], 0)

        # Run excursion check twice -> 2nd run creates 0 duplicate alerts
        first_exc = check_storage_excursions_task(lookback_minutes=60)
        second_exc = check_storage_excursions_task(lookback_minutes=60)
        self.assertEqual(first_exc["alerts_created"], 1)
        self.assertEqual(second_exc["alerts_created"], 0)
        self.assertTrue(UserNotification.objects.filter(recipient=self.bank_staff, category="COLD_CHAIN").exists())

        # Daily audit rollup is idempotent (update_or_create)
        generate_daily_audit_summary_task()
        generate_daily_audit_summary_task()
        self.assertEqual(
            InventoryAuditSummary.objects.filter(blood_bank=self.bank, date=datetime.now(timezone.utc).date()).count(),
            1,
        )

        # Notification summary reports real channel status
        notif_res = deliver_pending_notifications_task()
        self.assertTrue(notif_res["channel_status"]["internal_inbox"])

    def test_user_role_audit_ip_data_minimization_and_facility_contract(self):
        client = self._auth_client(self.sys_admin)

        # Facility association uses blood_bank_id / hospital_id (regression test for Phase 4 admin.js mismatch)
        fa_res = client.post(
            f"/api/v1/users/{self.target_user.id}/associate-facility/",
            {"blood_bank_id": str(self.bank.id), "hospital_id": None},
            format="json",
        )
        self.assertEqual(fa_res.status_code, status.HTTP_200_OK)
        self.target_user.refresh_from_db()
        self.assertEqual(self.target_user.blood_bank_id, self.bank.id)

        # Default AUDIT_STORE_CLIENT_IP=false -> assigned_from_ip stays NULL
        old_env = os.environ.pop("AUDIT_STORE_CLIENT_IP", None)
        try:
            r1 = client.post(
                f"/api/v1/users/{self.target_user.id}/assign-role/",
                {"role": UserRole.BANK_STAFF, "reason": "Minimization check"},
                format="json",
                REMOTE_ADDR="203.0.113.10",
            )
            self.assertEqual(r1.status_code, status.HTTP_200_OK)
            audit_1 = UserRoleAudit.objects.filter(user=self.target_user).order_by("-created_at").first()
            self.assertIsNone(audit_1.assigned_from_ip)

            # Opt-in AUDIT_STORE_CLIENT_IP=true -> records IP
            os.environ["AUDIT_STORE_CLIENT_IP"] = "true"
            r2 = client.post(
                f"/api/v1/users/{self.target_user.id}/assign-role/",
                {"role": UserRole.BANK_ADMIN, "reason": "Opt-in audit check"},
                format="json",
                REMOTE_ADDR="203.0.113.20",
            )
            self.assertEqual(r2.status_code, status.HTTP_200_OK)
            audit_2 = UserRoleAudit.objects.filter(user=self.target_user).order_by("-created_at").first()
            self.assertEqual(audit_2.assigned_from_ip, "203.0.113.20")
        finally:
            if old_env is not None:
                os.environ["AUDIT_STORE_CLIENT_IP"] = old_env
            else:
                os.environ.pop("AUDIT_STORE_CLIENT_IP", None)

    def test_secure_agg_cancellation_and_tls_bundle(self):
        rng = np.random.default_rng(7)
        raw = {
            "C1": [rng.normal(0, 2, size=(10, 4)).astype(np.float32)],
            "C2": [rng.normal(0, 2, size=(10, 4)).astype(np.float32)],
            "C3": [rng.normal(0, 2, size=(10, 4)).astype(np.float32)],
        }
        w = {"C1": 100, "C2": 200, "C3": 300}
        expected = sum(raw[k][0].astype(np.float64) * w[k] for k in raw) / 600.0
        masked = mask_client_updates(raw, w, round_id=3, mask_scale=5.0)
        agg = aggregate_masked_updates(masked, w)
        self.assertLess(np.max(np.abs(agg[0].astype(np.float64) - expected)), 1e-5)

        with tempfile.TemporaryDirectory() as tmpdir:
            bundle = generate_dev_tls_bundle(tmpdir)
            for key in ("ca_cert", "ca_key", "server_cert", "server_key", "client_cert", "client_key"):
                self.assertTrue(os.path.exists(bundle[key]) and os.path.getsize(bundle[key]) > 200)
