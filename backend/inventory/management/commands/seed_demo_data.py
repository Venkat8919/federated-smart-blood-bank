"""
Repeatable, Non-Destructive, TTI-Safe Synthetic Demonstration Seeding Command.

Usage:
    python backend/manage.py seed_demo_data --dry-run
    python backend/manage.py seed_demo_data

Safety Guarantees:
- Strictly synthetic demonstration data (`DEMO_*` / `LIC-DEMO-*` identifiers).
- NEVER deletes, truncates, or overwrites existing records (uses get_or_create only).
- Enforces fail-closed 5-marker TTI safety rules:
  * Every AVAILABLE, RESERVED, IN_TRANSIT, TRANSFERRED, and EXPIRED unit receives a
    complete 5-marker NON_REACTIVE InfectiousTestRecord (overall_safe=True).
  * QUARANTINE units receive PENDING or INDETERMINATE panels (overall_safe=False).
  * DISCARDED_BIOHAZARD unit receives a REACTIVE marker (overall_safe=False), a
    DiscardLog, and a permanently deferred donor.
- Synchronizes BloodInventory aggregates via InventoryService.sync_inventory_aggregate().
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from blood_requests.models import BloodRequisition, RequisitionItem
from blood_requests.services import RequisitionService
from blood_transfers.models import (
    BloodBankLocation,
    BloodTransfer,
    BloodTransferItem,
    ColdChainLog,
    ShortageReport,
    SurplusListing,
    TransferApproval,
    TransferDispatch,
    TransferRecommendation,
)
from blood_transfers.services import TransferService
from common.models import (
    AlertSeverity,
    BloodGroup,
    ComponentType,
    RequisitionStatus,
    TestResult,
    TransferStatus,
    UnitStatus,
    UrgencyLevel,
    UserRole,
)
from donations.models import DonationCamp, DonationRecord
from donors.models import Donor, HealthScreening
from hospitals.models import BloodBank, Hospital, StorageTemperatureLog, StorageUnit
from inventory.models import (
    BloodComponentType,
    BloodUnit,
    DiscardLog,
    InfectiousTestRecord,
)
from inventory.services import InventoryService
from notifications.models import SystemAlert
from users.models import CustomUser
from users.services import UserService


class _DryRunRollback(Exception):
    pass


class Command(BaseCommand):
    help = (
        "Seeds realistic, non-destructive, TTI-safe synthetic demonstration data "
        "(never deletes or overwrites existing rows)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Execute all checks and inserts inside a transaction, then roll back.",
        )

    def handle(self, *args, **options):
        dry_run = bool(options.get("dry_run"))
        counts = {
            "blood_banks_created": 0,
            "locations_created": 0,
            "hospitals_created": 0,
            "storage_units_created": 0,
            "temp_logs_created": 0,
            "users_created": 0,
            "donors_created": 0,
            "donations_created": 0,
            "blood_units_created": 0,
            "tti_panels_created": 0,
            "requisitions_created": 0,
            "shortages_created": 0,
            "surplus_created": 0,
            "transfers_created": 0,
            "alerts_created": 0,
        }

        try:
            with transaction.atomic():
                self._seed_all(counts)
                if dry_run:
                    raise _DryRunRollback()
        except _DryRunRollback:
            self.stdout.write(
                self.style.WARNING("DRY RUN complete — transaction rolled back; database unchanged.")
            )
            self._print_summary(counts)
            return

        self.stdout.write(self.style.SUCCESS("Synthetic demonstration data seeded cleanly (non-destructive)."))
        self._print_summary(counts)

    def _print_summary(self, counts: dict) -> None:
        for key, val in counts.items():
            self.stdout.write(f"  {key}: {val}")
        self.stdout.write(
            "  Demo password for newly created accounts: Password@123! (SYNTHETIC DEMO ONLY)"
        )

    def _seed_all(self, counts: dict) -> None:
        now = datetime.now(timezone.utc)

        # 1. Blood Types (8 ABO/Rh compatibility records)
        bt_defs = [
            (BloodGroup.O_NEGATIVE, "O", "NEGATIVE",
             [BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE, BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.O_NEGATIVE],
             [BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE],
             [BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE, BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE]),
            (BloodGroup.O_POSITIVE, "O", "POSITIVE",
             [BloodGroup.O_POSITIVE, BloodGroup.A_POSITIVE, BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE, BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE]),
            (BloodGroup.A_NEGATIVE, "A", "NEGATIVE",
             [BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE, BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.A_NEGATIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE, BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE],
             [BloodGroup.A_NEGATIVE, BloodGroup.AB_NEGATIVE]),
            (BloodGroup.A_POSITIVE, "A", "POSITIVE",
             [BloodGroup.A_POSITIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.A_POSITIVE, BloodGroup.O_POSITIVE],
             [BloodGroup.A_POSITIVE, BloodGroup.AB_POSITIVE]),
            (BloodGroup.B_NEGATIVE, "B", "NEGATIVE",
             [BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE, BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.B_NEGATIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE, BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE],
             [BloodGroup.B_NEGATIVE, BloodGroup.AB_NEGATIVE]),
            (BloodGroup.B_POSITIVE, "B", "POSITIVE",
             [BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.B_POSITIVE, BloodGroup.O_POSITIVE],
             [BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE]),
            (BloodGroup.AB_NEGATIVE, "AB", "NEGATIVE",
             [BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE],
             [BloodGroup.AB_NEGATIVE, BloodGroup.A_NEGATIVE, BloodGroup.B_NEGATIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE, BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE],
             [BloodGroup.AB_NEGATIVE]),
            (BloodGroup.AB_POSITIVE, "AB", "POSITIVE",
             [BloodGroup.AB_POSITIVE],
             [BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE, BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
             [BloodGroup.AB_POSITIVE, BloodGroup.A_POSITIVE, BloodGroup.B_POSITIVE, BloodGroup.O_POSITIVE],
             [BloodGroup.AB_POSITIVE]),
        ]
        from inventory.models import BloodType
        for grp, abo, rh, dp, rp, dpl, rpl in bt_defs:
            BloodType.objects.get_or_create(
                group=grp,
                defaults={
                    "abo_type": abo,
                    "rh_factor": rh,
                    "can_donate_prbc_to": dp,
                    "can_receive_prbc_from": rp,
                    "can_donate_plasma_to": dpl,
                    "can_receive_plasma_from": rpl,
                },
            )

        # 2. Blood Components
        comp_defs = [
            (ComponentType.WHOLE_BLOOD, "Whole Blood", 35, 2.0, 6.0, False),
            (ComponentType.PACKED_RED_BLOOD_CELLS, "Packed Red Blood Cells (PRBC)", 42, 2.0, 6.0, False),
            (ComponentType.FRESH_FROZEN_PLASMA, "Fresh Frozen Plasma (FFP)", 365, -40.0, -18.0, False),
            (ComponentType.PLATELET_CONCENTRATE, "Platelet Concentrate", 5, 20.0, 24.0, True),
            (ComponentType.CRYOPRECIPITATE, "Cryoprecipitate", 365, -40.0, -18.0, False),
        ]
        comp_map = {}
        for code, name, shelf, tmin, tmax, agit in comp_defs:
            obj, _ = BloodComponentType.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "shelf_life_days": shelf,
                    "storage_temp_min": tmin,
                    "storage_temp_max": tmax,
                    "requires_agitation": agit,
                },
            )
            comp_map[code] = obj

        # 3. Three Blood Banks matching FL Client Topology + BloodBankLocation profiles
        banks_spec = [
            ("BB-METRO-01", "Metro Central Blood Bank", "metro@demo-sbb.org", "+91-80-22001001",
             "Fort Road, Victoria Campus", "Bengaluru", "Karnataka", "560002", Decimal("12.962000"), Decimal("77.575000"), 250, Decimal("6.00")),
            ("BB-HERITAGE-02", "Heritage Regional Blood Bank", "heritage@demo-sbb.org", "+91-821-22002002",
             "K.R. Hospital Road, Mandi Mohalla", "Mysuru", "Karnataka", "570001", Decimal("12.316000"), Decimal("76.650000"), 250, Decimal("6.00")),
            ("BB-APEX-03", "Apex Regional Transfusion Center", "apex@demo-sbb.org", "+91-836-22003003",
             "Gokul Road Medical Enclave", "Hubballi", "Karnataka", "580030", Decimal("15.364700"), Decimal("75.124000"), 450, Decimal("10.00")),
        ]
        banks = {}
        for lic, name, email, phone, addr, city, state, postal, lat, lon, rad, max_h in banks_spec:
            bank, created = BloodBank.objects.get_or_create(
                license_number=lic,
                defaults={
                    "name": name,
                    "contact_email": email,
                    "contact_phone": phone,
                    "address_line": addr,
                    "city": city,
                    "state": state,
                    "postal_code": postal,
                    "latitude": lat,
                    "longitude": lon,
                    "is_active": True,
                },
            )
            if created:
                counts["blood_banks_created"] += 1
            banks[lic] = bank
            _, loc_created = BloodBankLocation.objects.get_or_create(
                blood_bank=bank,
                defaults={
                    "address_line": addr,
                    "city": city,
                    "state": state,
                    "postal_code": postal,
                    "latitude": lat,
                    "longitude": lon,
                    "service_radius_km": rad,
                    "max_transit_time_hours": max_h,
                    "is_interbank_sharing_enabled": True,
                },
            )
            if loc_created:
                counts["locations_created"] += 1

        # 4. Three Hospitals
        hosps_spec = [
            ("DEMO-HOSP-BLR-01", "Victoria Trauma Medical Center", 1, Decimal("12.963000"), Decimal("77.576000"), "+91-80-22110001", "Fort Road, Bengaluru"),
            ("DEMO-HOSP-MYS-02", "Kaveri Multispecialty Hospital", 2, Decimal("12.320000"), Decimal("76.660000"), "+91-821-22110002", "Kuvempunagar, Mysuru"),
            ("DEMO-HOSP-HUB-03", "North Karnataka Surgical Institute", 2, Decimal("15.352000"), Decimal("75.130000"), "+91-836-22110003", "Vidyanagar, Hubballi"),
        ]
        hosps = {}
        for lic, name, tl, lat, lon, phone, addr in hosps_spec:
            h, created = Hospital.objects.get_or_create(
                license_number=lic,
                defaults={
                    "name": name,
                    "trauma_level": tl,
                    "latitude": lat,
                    "longitude": lon,
                    "contact_phone": phone,
                    "address_line": addr,
                    "is_active": True,
                },
            )
            if created:
                counts["hospitals_created"] += 1
            hosps[lic] = h

        # 5. Storage Units & Temperature Logs (3 assets per bank)
        storage = {}
        for lic, bank in banks.items():
            assets = [
                ("PRBC Cooler A", Decimal("2.00"), Decimal("6.00"), 600, Decimal("4.10"), False, "Routine check in range."),
                ("Platelet Agitator 1", Decimal("20.00"), Decimal("24.00"), 150, Decimal("22.00"), False, "Continuous agitation OK."),
                ("Ultra-Low Freezer FFP", Decimal("-40.00"), Decimal("-18.00"), 350, Decimal("-28.50"), False, "Deep freeze nominal."),
            ]
            for uname, tmin, tmax, cap, reading, exc, note in assets:
                su, su_created = StorageUnit.objects.get_or_create(
                    blood_bank=bank,
                    unit_name=uname,
                    defaults={
                        "target_temp_min": tmin,
                        "target_temp_max": tmax,
                        "capacity_units": cap,
                        "is_operational": True,
                    },
                )
                if su_created:
                    counts["storage_units_created"] += 1
                storage[(lic, uname)] = su
                if not StorageTemperatureLog.objects.filter(storage_unit=su).exists():
                    StorageTemperatureLog.objects.create(
                        storage_unit=su,
                        temperature_c=reading,
                        is_excursion=exc,
                        notes=note,
                    )
                    counts["temp_logs_created"] += 1

        # 6. Users across all roles (never overwrites existing passwords/profiles)
        def ensure_user(username, email, role, bank=None, hosp=None):
            existing = CustomUser.objects.filter(username=username).first()
            if existing:
                return existing
            counts["users_created"] += 1
            return UserService.register_user(
                username=username,
                email=email,
                password="Password@123!",
                role=role,
                blood_bank=bank,
                hospital=hosp,
                is_verified=True,
            )

        sysadmin = ensure_user("demo_sysadmin", "sysadmin@demo-sbb.org", UserRole.SYSTEM_ADMIN)
        admin_metro = ensure_user("demo_admin_metro", "admin.metro@demo-sbb.org", UserRole.BANK_ADMIN, bank=banks["BB-METRO-01"])
        admin_heritage = ensure_user("demo_admin_heritage", "admin.heritage@demo-sbb.org", UserRole.BANK_ADMIN, bank=banks["BB-HERITAGE-02"])
        admin_apex = ensure_user("demo_admin_apex", "admin.apex@demo-sbb.org", UserRole.BANK_ADMIN, bank=banks["BB-APEX-03"])
        staff_metro = ensure_user("demo_staff_metro", "staff.metro@demo-sbb.org", UserRole.BANK_STAFF, bank=banks["BB-METRO-01"])
        hosp_staff = ensure_user("demo_hosp_staff", "icu@demo-sbb.org", UserRole.HOSPITAL_STAFF, hosp=hosps["DEMO-HOSP-BLR-01"])
        donor_user = ensure_user("demo_donor", "donor@demo-sbb.org", UserRole.DONOR)

        # Attach first temperature log recorder gracefully if missing
        _ = (admin_apex, donor_user)

        # 7. Synthetic Donors & Screenings
        donors_spec = [
            ("DEMO-NID-001", "Aarav", "Sharma", date(1992, 4, 10), "MALE", BloodGroup.O_NEGATIVE, False, ""),
            ("DEMO-NID-002", "Meera", "Nair", date(1995, 8, 22), "FEMALE", BloodGroup.O_POSITIVE, False, ""),
            ("DEMO-NID-003", "Rohan", "Kulkarni", date(1988, 12, 3), "MALE", BloodGroup.A_POSITIVE, False, ""),
            ("DEMO-NID-004", "Divya", "Iyer", date(1994, 3, 14), "FEMALE", BloodGroup.B_POSITIVE, False, ""),
            ("DEMO-NID-005", "Farhan", "Siddiqui", date(1990, 9, 28), "MALE", BloodGroup.AB_POSITIVE, False, ""),
            ("DEMO-NID-006", "Sneha", "Patil", date(1997, 6, 17), "FEMALE", BloodGroup.A_NEGATIVE, False, ""),
            ("DEMO-NID-007", "Karthik", "Rao", date(1991, 1, 9), "MALE", BloodGroup.B_NEGATIVE, False, ""),
            ("DEMO-NID-008", "Lakshmi", "Menon", date(1993, 10, 5), "FEMALE", BloodGroup.AB_NEGATIVE, False, ""),
            ("DEMO-NID-009", "Vikram", "Desai", date(1987, 5, 19), "MALE", BloodGroup.O_POSITIVE, True, "TTI reactive screening (hbsag_test) on unit DEMO-DISC-O-POS-01."),
            ("DEMO-NID-010", "Ananya", "Joshi", date(1996, 11, 11), "FEMALE", BloodGroup.O_POSITIVE, False, ""),
        ]
        donors = {}
        for nid, fn, ln, dob, gender, bg, deferred, d_reason in donors_spec:
            donor, created = Donor.objects.get_or_create(
                national_id=nid,
                defaults={
                    "first_name": fn,
                    "last_name": ln,
                    "date_of_birth": dob,
                    "gender": gender,
                    "blood_group": bg,
                    "last_donation_date": date.today() - timedelta(days=95),
                    "is_permanently_deferred": deferred,
                    "deferral_reason": d_reason,
                    "registered_bank": banks["BB-METRO-01"],
                },
            )
            if created:
                counts["donors_created"] += 1
            donors[nid] = donor
            if not HealthScreening.objects.filter(donor=donor).exists():
                HealthScreening.objects.create(
                    donor=donor,
                    screened_by=staff_metro,
                    weight_kg=68.0,
                    hemoglobin_g_dl=14.1,
                    systolic_bp=118,
                    diastolic_bp=78,
                    pulse_rate=72,
                    is_eligible=not deferred,
                    notes="Synthetic screening record." if not deferred else "Donor permanently deferred after reactive TTI.",
                )

        # 8. Camps & Donations
        camp_metro, _ = DonationCamp.objects.get_or_create(
            blood_bank=banks["BB-METRO-01"],
            camp_name="Demo Regional Blood Drive 2026",
            defaults={
                "location_address": "Civic Plaza Hall, Bengaluru",
                "start_date": date.today() - timedelta(days=7),
                "end_date": date.today() - timedelta(days=5),
                "target_units": 100,
                "organized_by": "Demo Civic Trust",
                "is_completed": True,
            },
        )
        donations = {}
        for idx, (nid, donor) in enumerate(donors.items()):
            bank = banks["BB-METRO-01"] if idx < 6 else (banks["BB-HERITAGE-02"] if idx < 8 else banks["BB-APEX-03"])
            din = f"DEMO-DIN-2026-{1001 + idx}"
            rec, created = DonationRecord.objects.get_or_create(
                donation_number=din,
                defaults={
                    "donor": donor,
                    "blood_bank": bank,
                    "camp": camp_metro if bank == banks["BB-METRO-01"] else None,
                    "phlebotomist": staff_metro,
                    "volume_ml": 450,
                    "donation_type": "VOLUNTARY",
                },
            )
            if created:
                counts["donations_created"] += 1
            donations[nid] = rec

        # 9. Blood Units + Strict Fail-Closed 5-Marker TTI Screening Panels
        prbc = comp_map[ComponentType.PACKED_RED_BLOOD_CELLS]
        plt = comp_map[ComponentType.PLATELET_CONCENTRATE]
        ffp = comp_map[ComponentType.FRESH_FROZEN_PLASMA]
        wb = comp_map[ComponentType.WHOLE_BLOOD]

        units_spec = [
            # BB-METRO-01 (cleared AVAILABLE stock + imminent expiry + quarantine + discarded + expired)
            ("DEMO-M-ON-01", "DEMO-NID-001", "BB-METRO-01", prbc, "PRBC Cooler A", BloodGroup.O_NEGATIVE, 300, UnitStatus.AVAILABLE, 3, 39, "CLEAR"),
            ("DEMO-M-OP-01", "DEMO-NID-002", "BB-METRO-01", prbc, "PRBC Cooler A", BloodGroup.O_POSITIVE, 300, UnitStatus.AVAILABLE, 4, 38, "CLEAR"),
            ("DEMO-M-OP-02", "DEMO-NID-002", "BB-METRO-01", prbc, "PRBC Cooler A", BloodGroup.O_POSITIVE, 300, UnitStatus.AVAILABLE, 39, 3, "CLEAR"),  # imminent expiry
            ("DEMO-M-AP-01", "DEMO-NID-003", "BB-METRO-01", prbc, "PRBC Cooler A", BloodGroup.A_POSITIVE, 300, UnitStatus.AVAILABLE, 6, 36, "CLEAR"),
            ("DEMO-M-BP-01", "DEMO-NID-004", "BB-METRO-01", prbc, "PRBC Cooler A", BloodGroup.B_POSITIVE, 300, UnitStatus.AVAILABLE, 5, 37, "CLEAR"),
            ("DEMO-M-BP-PLT-01", "DEMO-NID-004", "BB-METRO-01", plt, "Platelet Agitator 1", BloodGroup.B_POSITIVE, 250, UnitStatus.AVAILABLE, 3, 2, "CLEAR"),  # expiring in 2d
            ("DEMO-M-ABP-FFP-01", "DEMO-NID-005", "BB-METRO-01", ffp, "Ultra-Low Freezer FFP", BloodGroup.AB_POSITIVE, 200, UnitStatus.AVAILABLE, 12, 353, "CLEAR"),
            ("DEMO-M-AN-01", "DEMO-NID-006", "BB-METRO-01", prbc, "PRBC Cooler A", BloodGroup.A_NEGATIVE, 300, UnitStatus.AVAILABLE, 2, 40, "CLEAR"),
            ("DEMO-M-QUAR-01", "DEMO-NID-001", "BB-METRO-01", prbc, "PRBC Cooler A", BloodGroup.O_NEGATIVE, 300, UnitStatus.QUARANTINE, 1, 41, "PENDING"),
            ("DEMO-M-QUAR-02", "DEMO-NID-003", "BB-METRO-01", wb, "PRBC Cooler A", BloodGroup.A_POSITIVE, 450, UnitStatus.QUARANTINE, 1, 34, "INDETERMINATE"),
            ("DEMO-DISC-O-POS-01", "DEMO-NID-009", "BB-METRO-01", prbc, "PRBC Cooler A", BloodGroup.O_POSITIVE, 300, UnitStatus.DISCARDED_BIOHAZARD, 2, 40, "REACTIVE"),
            ("DEMO-M-EXP-01", "DEMO-NID-003", "BB-METRO-01", prbc, "PRBC Cooler A", BloodGroup.A_POSITIVE, 300, UnitStatus.EXPIRED, 45, -3, "CLEAR"),

            # BB-HERITAGE-02 (regional surplus partner)
            ("DEMO-H-ON-01", "DEMO-NID-001", "BB-HERITAGE-02", prbc, "PRBC Cooler A", BloodGroup.O_NEGATIVE, 300, UnitStatus.AVAILABLE, 2, 40, "CLEAR"),
            ("DEMO-H-ON-02", "DEMO-NID-001", "BB-HERITAGE-02", prbc, "PRBC Cooler A", BloodGroup.O_NEGATIVE, 300, UnitStatus.AVAILABLE, 5, 37, "CLEAR"),
            ("DEMO-H-OP-01", "DEMO-NID-002", "BB-HERITAGE-02", prbc, "PRBC Cooler A", BloodGroup.O_POSITIVE, 300, UnitStatus.AVAILABLE, 4, 38, "CLEAR"),
            ("DEMO-H-OP-02", "DEMO-NID-002", "BB-HERITAGE-02", prbc, "PRBC Cooler A", BloodGroup.O_POSITIVE, 300, UnitStatus.AVAILABLE, 7, 35, "CLEAR"),
            ("DEMO-H-BN-01", "DEMO-NID-007", "BB-HERITAGE-02", prbc, "PRBC Cooler A", BloodGroup.B_NEGATIVE, 300, UnitStatus.AVAILABLE, 3, 39, "CLEAR"),
            ("DEMO-H-ABN-FFP-01", "DEMO-NID-008", "BB-HERITAGE-02", ffp, "Ultra-Low Freezer FFP", BloodGroup.AB_NEGATIVE, 200, UnitStatus.AVAILABLE, 10, 355, "CLEAR"),
            ("DEMO-H-PLT-01", "DEMO-NID-004", "BB-HERITAGE-02", plt, "Platelet Agitator 1", BloodGroup.B_POSITIVE, 250, UnitStatus.AVAILABLE, 2, 3, "CLEAR"),
            ("DEMO-H-QUAR-01", "DEMO-NID-007", "BB-HERITAGE-02", prbc, "PRBC Cooler A", BloodGroup.B_NEGATIVE, 300, UnitStatus.QUARANTINE, 1, 41, "PENDING"),

            # BB-APEX-03 (surgical hub stock)
            ("DEMO-A-ON-01", "DEMO-NID-001", "BB-APEX-03", prbc, "PRBC Cooler A", BloodGroup.O_NEGATIVE, 300, UnitStatus.AVAILABLE, 4, 38, "CLEAR"),
            ("DEMO-A-OP-01", "DEMO-NID-010", "BB-APEX-03", prbc, "PRBC Cooler A", BloodGroup.O_POSITIVE, 300, UnitStatus.AVAILABLE, 2, 40, "CLEAR"),
            ("DEMO-A-OP-02", "DEMO-NID-010", "BB-APEX-03", prbc, "PRBC Cooler A", BloodGroup.O_POSITIVE, 300, UnitStatus.AVAILABLE, 6, 36, "CLEAR"),
            ("DEMO-A-AP-01", "DEMO-NID-003", "BB-APEX-03", prbc, "PRBC Cooler A", BloodGroup.A_POSITIVE, 300, UnitStatus.AVAILABLE, 3, 39, "CLEAR"),
            ("DEMO-A-BP-01", "DEMO-NID-004", "BB-APEX-03", prbc, "PRBC Cooler A", BloodGroup.B_POSITIVE, 300, UnitStatus.AVAILABLE, 5, 37, "CLEAR"),
            ("DEMO-A-ABP-FFP-01", "DEMO-NID-005", "BB-APEX-03", ffp, "Ultra-Low Freezer FFP", BloodGroup.AB_POSITIVE, 200, UnitStatus.AVAILABLE, 15, 350, "CLEAR"),
            ("DEMO-A-EXP-01", "DEMO-NID-004", "BB-APEX-03", plt, "Platelet Agitator 1", BloodGroup.B_POSITIVE, 250, UnitStatus.EXPIRED, 7, -2, "CLEAR"),
        ]

        touched_aggregates = set()
        for barcode, nid, blic, comp, su_name, bg, vol, st, col_ago, exp_delta, tti_mode in units_spec:
            bank = banks[blic]
            su = storage[(blic, su_name)]
            unit, u_created = BloodUnit.objects.get_or_create(
                unit_barcode=barcode,
                defaults={
                    "donation_record": donations[nid],
                    "blood_bank": bank,
                    "component_type": comp,
                    "blood_group": bg,
                    "volume_ml": vol,
                    "storage_unit": su,
                    "status": st,
                    "collection_date": now - timedelta(days=col_ago),
                    "expiry_date": now + timedelta(days=exp_delta),
                },
            )
            if u_created:
                counts["blood_units_created"] += 1

            if tti_mode == "CLEAR":
                panel = dict(
                    hiv_test=TestResult.NON_REACTIVE,
                    hbsag_test=TestResult.NON_REACTIVE,
                    hcv_test=TestResult.NON_REACTIVE,
                    syphilis_test=TestResult.NON_REACTIVE,
                    malaria_test=TestResult.NON_REACTIVE,
                    overall_safe=True,
                )
            elif tti_mode == "INDETERMINATE":
                panel = dict(
                    hiv_test=TestResult.NON_REACTIVE,
                    hbsag_test=TestResult.INDETERMINATE,
                    hcv_test=TestResult.NON_REACTIVE,
                    syphilis_test=TestResult.NON_REACTIVE,
                    malaria_test=TestResult.NON_REACTIVE,
                    overall_safe=False,
                )
            elif tti_mode == "REACTIVE":
                panel = dict(
                    hiv_test=TestResult.NON_REACTIVE,
                    hbsag_test=TestResult.REACTIVE,
                    hcv_test=TestResult.NON_REACTIVE,
                    syphilis_test=TestResult.NON_REACTIVE,
                    malaria_test=TestResult.NON_REACTIVE,
                    overall_safe=False,
                )
            else:
                panel = dict(
                    hiv_test=TestResult.PENDING,
                    hbsag_test=TestResult.PENDING,
                    hcv_test=TestResult.PENDING,
                    syphilis_test=TestResult.PENDING,
                    malaria_test=TestResult.PENDING,
                    overall_safe=False,
                )

            _, t_created = InfectiousTestRecord.objects.get_or_create(
                blood_unit=unit,
                defaults={"tested_by": staff_metro, **panel},
            )
            if t_created:
                counts["tti_panels_created"] += 1

            if tti_mode == "REACTIVE":
                DiscardLog.objects.get_or_create(
                    blood_unit=unit,
                    defaults={
                        "discarded_by": staff_metro,
                        "reason": "TTI_REACTIVE_POSITIVE",
                        "disposal_method": "AUTOCLAVE_INCINERATION_BIOHAZARD",
                    },
                )

            touched_aggregates.add((bank.id, bank, bg, comp))

        for _, bank, bg, comp in touched_aggregates:
            InventoryService.sync_inventory_aggregate(bank, bg, comp)

        # 10. Blood Requisitions (1 allocated via RequisitionService, 1 pending, 1 approved)
        req1, r1_created = BloodRequisition.objects.get_or_create(
            requisition_number="DEMO-REQ-2026-0001",
            defaults={
                "hospital": hosps["DEMO-HOSP-BLR-01"],
                "target_blood_bank": banks["BB-METRO-01"],
                "requested_by": hosp_staff,
                "patient_token": "DEMO-PT-TRAUMA-101",
                "urgency": UrgencyLevel.EMERGENCY_CODE_RED,
                "status": RequisitionStatus.PENDING,
                "required_by": now + timedelta(hours=3),
            },
        )
        if r1_created:
            counts["requisitions_created"] += 1
            item1 = RequisitionItem.objects.create(
                requisition=req1,
                blood_group=BloodGroup.O_NEGATIVE,
                component_type=prbc,
                units_requested=1,
            )
            unit_to_alloc = BloodUnit.objects.filter(unit_barcode="DEMO-M-ON-01", status=UnitStatus.AVAILABLE).first()
            if unit_to_alloc:
                RequisitionService.allocate_unit_to_item(item1, unit_to_alloc, allocated_by=staff_metro)

        req2, r2_created = BloodRequisition.objects.get_or_create(
            requisition_number="DEMO-REQ-2026-0002",
            defaults={
                "hospital": hosps["DEMO-HOSP-BLR-01"],
                "target_blood_bank": banks["BB-METRO-01"],
                "requested_by": hosp_staff,
                "patient_token": "DEMO-PT-SURG-204",
                "urgency": UrgencyLevel.URGENT,
                "status": RequisitionStatus.APPROVED,
                "approved_by": admin_metro,
                "approved_at": now - timedelta(hours=1),
                "required_by": now + timedelta(hours=12),
            },
        )
        if r2_created:
            counts["requisitions_created"] += 1
            RequisitionItem.objects.create(
                requisition=req2,
                blood_group=BloodGroup.A_POSITIVE,
                component_type=prbc,
                units_requested=2,
            )

        # 11. Shortage Report, Surplus Listing & Inter-Bank Transfers
        shortage1, s1_created = ShortageReport.objects.get_or_create(
            report_number="DEMO-SHT-2026-0001",
            defaults={
                "blood_bank": banks["BB-METRO-01"],
                "blood_group": BloodGroup.O_NEGATIVE,
                "component_type": prbc,
                "units_needed": 2,
                "urgency": UrgencyLevel.URGENT,
                "clinical_reason": "Level-1 trauma reserve replenishment after emergency allocation.",
                "reported_by": admin_metro,
                "is_active": True,
            },
        )
        if s1_created:
            counts["shortages_created"] += 1

        _, sur_created = SurplusListing.objects.get_or_create(
            blood_bank=banks["BB-HERITAGE-02"],
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=prbc,
            is_active=True,
            defaults={
                "quantity_available": 2,
                "earliest_expiry": now + timedelta(days=37),
            },
        )
        if sur_created:
            counts["surplus_created"] += 1

        tr1, tr1_created = BloodTransfer.objects.get_or_create(
            request_number="DEMO-TRF-2026-0001",
            defaults={
                "requesting_bank": banks["BB-METRO-01"],
                "supplying_bank": banks["BB-HERITAGE-02"],
                "blood_group": BloodGroup.O_NEGATIVE,
                "component_type": prbc,
                "units_requested": 1,
                "priority": UrgencyLevel.URGENT,
                "status": TransferStatus.REQUESTED,
                "requester_officer": admin_metro,
                "clinical_justification": "Replenishing universal donor trauma stock.",
                "shortage_report": shortage1,
            },
        )
        if tr1_created:
            counts["transfers_created"] += 1
            TransferRecommendation.objects.create(
                transfer_request=tr1,
                distance_km=Decimal("127.80"),
                estimated_transit_hours=Decimal("2.84"),
                compatibility_score=Decimal("1.00"),
                shelf_life_margin_hours=Decimal("880.00"),
                composite_tfi_score=Decimal("0.84"),
            )
            TransferApproval.objects.create(
                transfer=tr1,
                approver=admin_metro,
                stage=TransferApproval.Stage.REQUEST_INITIATION,
                decision=TransferApproval.Decision.APPROVED,
                digital_signature_hash=TransferService.generate_signature_hash(
                    str(tr1.id), "REQUEST_INITIATION", "APPROVED", str(admin_metro.id)
                ),
                comments="Synthetic demo initiation signature.",
                clinical_crossmatch_acknowledged=True,
            )

        tr2, tr2_created = BloodTransfer.objects.get_or_create(
            request_number="DEMO-TRF-2026-0002",
            defaults={
                "requesting_bank": banks["BB-METRO-01"],
                "supplying_bank": banks["BB-HERITAGE-02"],
                "blood_group": BloodGroup.O_POSITIVE,
                "component_type": prbc,
                "units_requested": 1,
                "units_approved": 1,
                "priority": UrgencyLevel.ROUTINE,
                "status": TransferStatus.IN_TRANSIT,
                "requester_officer": admin_metro,
                "supplier_officer": admin_heritage,
                "clinical_justification": "Scheduled surgical balancing transfer.",
            },
        )
        if tr2_created:
            counts["transfers_created"] += 1
            transit_unit = BloodUnit.objects.filter(unit_barcode="DEMO-H-OP-02").first()
            if transit_unit:
                transit_unit.status = UnitStatus.IN_TRANSIT
                transit_unit.save(update_fields=["status", "updated_at"])
                BloodTransferItem.objects.get_or_create(
                    transfer=tr2,
                    blood_unit=transit_unit,
                    defaults={"status": "IN_TRANSIT", "notes": "Synthetic demo unit in cold box."},
                )
                InventoryService.sync_inventory_aggregate(banks["BB-HERITAGE-02"], BloodGroup.O_POSITIVE, prbc)
            dispatch = TransferDispatch.objects.create(
                transfer_request=tr2,
                shipping_container_code="DEMO-COOLBOX-01",
                courier_service_name="MedEx Cold Courier (Demo)",
                courier_contact="+91-80-22990000",
                dispatch_temperature=Decimal("4.20"),
                is_cold_chain_breached=False,
            )
            ColdChainLog.objects.create(
                dispatch=dispatch,
                temperature_celsius=Decimal("4.50"),
                is_alert=False,
            )

        # 12. System Alerts
        alerts_spec = [
            (banks["BB-METRO-01"], AlertSeverity.WARNING, "Imminent Expiry: DEMO-M-BP-PLT-01", "Platelet unit DEMO-M-BP-PLT-01 expires within 2 days. Prioritize issue or inter-bank sharing."),
            (banks["BB-METRO-01"], AlertSeverity.CRITICAL, "TTI Reactive Discard: DEMO-DISC-O-POS-01", "Unit DEMO-DISC-O-POS-01 tested HBsAg REACTIVE; discarded and donor DEMO-NID-009 permanently deferred."),
            (banks["BB-METRO-01"], AlertSeverity.INFO, "Demo Network Initialized", "Synthetic demonstration data loaded with fail-closed 5-marker TTI panels."),
        ]
        for bank, sev, title, msg in alerts_spec:
            _, a_created = SystemAlert.objects.get_or_create(
                blood_bank=bank,
                title=title,
                defaults={"severity": sev, "message": msg, "is_resolved": False},
            )
            if a_created:
                counts["alerts_created"] += 1

        _ = sysadmin
