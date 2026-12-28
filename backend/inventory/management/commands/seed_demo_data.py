"""
Comprehensive, Repeatable, Non-Destructive Demo Data Seeding Command for FedBlood.AI.

Usage:
    python backend/manage.py seed_demo_data --dry-run
    python backend/manage.py seed_demo_data
    python backend/manage.py seed_demo_data --cleanup-demo

Guarantees:
- Deterministic, fictional Indian demo data marked with `DEMO-` / `demo_` / `LIC-DEMO-` identifiers.
- Strictly idempotent: running multiple times never creates duplicate records.
- Never deletes, truncates, or overwrites existing real/dev user accounts or facilities.
- Preserves fail-closed 5-marker TTI safety consistency on all blood units.
- Synchronizes BloodInventory aggregates via InventoryService.sync_inventory_aggregate().
- Executes inside a single atomic transaction (no partial writes on failure).
"""

import random
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from analytics.models import InventoryAuditSummary, TransferMetric
from blood_requests.models import BloodRequisition, RequisitionItem
from blood_transfers.models import (
    BloodBankLocation,
    BloodTransfer,
    ColdChainLog,
    ShortageReport,
    SurplusListing,
    TransferDispatch,
)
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
from donors.models import AppointmentStatus, DonationAppointment, Donor, HealthScreening
from hospitals.models import BloodBank, Hospital, StorageTemperatureLog, StorageUnit
from inventory.models import (
    BloodComponentType,
    BloodType,
    BloodUnit,
    DiscardLog,
    InfectiousTestRecord,
)
from inventory.services import InventoryService
from notifications.models import NotificationCategory, SystemAlert, UserNotification
from users.models import CustomUser

DEMO_PASSWORD = "Password@123!"

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan",
    "Krishna", "Ishaan", "Rohan", "Karthik", "Pranav", "Siddharth", "Vikram",
    "Rahul", "Nikhil", "Varun", "Harsh", "Dev", "Ananya", "Diya", "Saanvi",
    "Aadhya", "Kavya", "Priya", "Sneha", "Meera", "Pooja", "Divya",
    "Neha", "Swathi", "Anjali", "Riya", "Shreya", "Lakshmi", "Nandini", "Deepa",
    "Tanvi", "Ishita",
]

LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Reddy", "Nair", "Iyer", "Rao", "Kulkarni",
    "Deshmukh", "Joshi", "Mehta", "Gupta", "Singh", "Bhat", "Shetty", "Menon",
    "Pillai", "Choudhary", "Agarwal", "Banerjee", "Mukherjee", "Das", "Hegde",
    "Kamat", "Naidu", "Krishnan", "Subramanian", "Patil", "Gowda", "Mishra",
]

BLOOD_GROUP_WEIGHTS = [
    (BloodGroup.O_POSITIVE, 34),
    (BloodGroup.A_POSITIVE, 24),
    (BloodGroup.B_POSITIVE, 20),
    (BloodGroup.AB_POSITIVE, 7),
    (BloodGroup.O_NEGATIVE, 6),
    (BloodGroup.A_NEGATIVE, 4),
    (BloodGroup.B_NEGATIVE, 3),
    (BloodGroup.AB_NEGATIVE, 2),
]

DEMO_BLOOD_BANKS = [
    {
        "license_number": "BB-APEX-03",
        "name": "Apex Regional Transfusion Center",
        "contact_email": "ops.apex@smartbloodbank.org",
        "contact_phone": "+91-80-5550-0301",
        "address_line": "100 Medical Enclave",
        "city": "Bengaluru",
        "state": "Karnataka",
        "postal_code": "560001",
        "latitude": Decimal("12.971600"),
        "longitude": Decimal("77.594600"),
    },
    {
        "license_number": "LIC-DEMO-BB-METRO-01",
        "name": "Metro Central Blood Bank",
        "contact_email": "ops.metro@demo-bloodbank.org",
        "contact_phone": "+91-80-5551-0101",
        "address_line": "14 Residency Road",
        "city": "Bengaluru",
        "state": "Karnataka",
        "postal_code": "560025",
        "latitude": Decimal("12.972100"),
        "longitude": Decimal("77.606700"),
    },
    {
        "license_number": "LIC-DEMO-BB-HERITAGE-02",
        "name": "Heritage Regional Blood Center",
        "contact_email": "ops.heritage@demo-bloodbank.org",
        "contact_phone": "+91-821-5552-0201",
        "address_line": "88 Sayyaji Rao Road",
        "city": "Mysuru",
        "state": "Karnataka",
        "postal_code": "570001",
        "latitude": Decimal("12.305100"),
        "longitude": Decimal("76.655100"),
    },
    {
        "license_number": "LIC-DEMO-BB-DECCAN-04",
        "name": "Deccan Lifecare Blood Bank",
        "contact_email": "ops.deccan@demo-bloodbank.org",
        "contact_phone": "+91-40-5554-0401",
        "address_line": "22 Banjara Hills Road 12",
        "city": "Hyderabad",
        "state": "Telangana",
        "postal_code": "500034",
        "latitude": Decimal("17.412600"),
        "longitude": Decimal("78.448300"),
    },
    {
        "license_number": "LIC-DEMO-BB-COASTAL-05",
        "name": "Coastal Red Cross Blood Bank",
        "contact_email": "ops.coastal@demo-bloodbank.org",
        "contact_phone": "+91-44-5555-0501",
        "address_line": "50 Egmore High Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "postal_code": "600008",
        "latitude": Decimal("13.073200"),
        "longitude": Decimal("80.260900"),
    },
]

DEMO_HOSPITALS = [
    {
        "license_number": "HOSP-VICTORIA-01",
        "name": "Victoria General Hospital",
        "trauma_level": 1,
        "contact_phone": "+91-80-5550-0401",
        "address_line": "200 Hospital Road, Bengaluru, Karnataka 560002",
        "latitude": Decimal("12.963400"),
        "longitude": Decimal("77.573600"),
    },
    {
        "license_number": "LIC-DEMO-HOSP-STJOHNS-02",
        "name": "St. Johns Medical Center (Demo)",
        "trauma_level": 1,
        "contact_phone": "+91-80-5552-1102",
        "address_line": "Sarjapur Road, Koramangala, Bengaluru 560034",
        "latitude": Decimal("12.929800"),
        "longitude": Decimal("77.620400"),
    },
    {
        "license_number": "LIC-DEMO-HOSP-MYSURU-03",
        "name": "Kaveri Multi-Specialty Hospital (Demo)",
        "trauma_level": 2,
        "contact_phone": "+91-821-5553-2203",
        "address_line": "Bannimantap Main Road, Mysuru 570015",
        "latitude": Decimal("12.336000"),
        "longitude": Decimal("76.652000"),
    },
    {
        "license_number": "LIC-DEMO-HOSP-HYD-04",
        "name": "Charminar Trauma Institute (Demo)",
        "trauma_level": 1,
        "contact_phone": "+91-40-5554-3304",
        "address_line": "Somajiguda Circle, Hyderabad 500082",
        "latitude": Decimal("17.423900"),
        "longitude": Decimal("78.459000"),
    },
    {
        "license_number": "LIC-DEMO-HOSP-CHN-05",
        "name": "Marina Heart & Emergency Hospital (Demo)",
        "trauma_level": 2,
        "contact_phone": "+91-44-5555-4405",
        "address_line": "Anna Salai, Chennai 600002",
        "latitude": Decimal("13.060400"),
        "longitude": Decimal("80.249600"),
    },
]

BLOOD_TYPES_SPEC = [
    (BloodGroup.O_NEGATIVE, "O", "NEGATIVE",
     [BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE,
      BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE, BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE],
     [BloodGroup.O_NEGATIVE],
     [BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE],
     [BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE,
      BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE, BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE]),
    (BloodGroup.O_POSITIVE, "O", "POSITIVE",
     [BloodGroup.O_POSITIVE, BloodGroup.A_POSITIVE, BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE],
     [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
     [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
     [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE, BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE,
      BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE]),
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
     [BloodGroup.AB_NEGATIVE, BloodGroup.A_NEGATIVE, BloodGroup.B_NEGATIVE, BloodGroup.O_NEGATIVE],
     [BloodGroup.AB_NEGATIVE]),
    (BloodGroup.AB_POSITIVE, "AB", "POSITIVE",
     [BloodGroup.AB_POSITIVE],
     [BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE, BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE,
      BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE, BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
     [BloodGroup.AB_POSITIVE, BloodGroup.A_POSITIVE, BloodGroup.B_POSITIVE, BloodGroup.O_POSITIVE],
     [BloodGroup.AB_POSITIVE]),
]

COMPONENTS_SPEC = [
    (ComponentType.PACKED_RED_BLOOD_CELLS, "Packed Red Blood Cells (PRBC)", 42, Decimal("2.00"), Decimal("6.00"), False),
    (ComponentType.FRESH_FROZEN_PLASMA, "Fresh Frozen Plasma (FFP)", 365, Decimal("-30.00"), Decimal("-18.00"), False),
    (ComponentType.PLATELET_CONCENTRATE, "Platelet Concentrate", 5, Decimal("20.00"), Decimal("24.00"), True),
    (ComponentType.WHOLE_BLOOD, "Whole Blood", 35, Decimal("2.00"), Decimal("6.00"), False),
    (ComponentType.CRYOPRECIPITATE, "Cryoprecipitate", 365, Decimal("-30.00"), Decimal("-18.00"), False),
]


class _DryRunRollback(Exception):
    pass


def _weighted_choice(rng, pairs):
    total = sum(w for _, w in pairs)
    r = rng.uniform(0, total)
    acc = 0
    for val, w in pairs:
        acc += w
        if r <= acc:
            return val
    return pairs[0][0]


class Command(BaseCommand):
    help = (
        "Populates PostgreSQL with comprehensive, realistic, idempotent demo data "
        "(5 blood banks, 5 hospitals, staff, 120 donors, ~360 blood units, 60 requisitions, "
        "24 transfers, 120 notifications, and historical analytics summaries)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Execute inside a transaction and roll back without saving.",
        )
        parser.add_argument(
            "--cleanup-demo",
            action="store_true",
            help="Delete ONLY records created by this generator (DEMO-/demo_/LIC-DEMO- markers).",
        )

    def handle(self, *args, **options):
        if options.get("cleanup_demo"):
            self._cleanup_demo()
            return

        dry_run = bool(options.get("dry_run"))
        counts = {}
        try:
            with transaction.atomic():
                counts = self._seed()
                if dry_run:
                    raise _DryRunRollback()
        except _DryRunRollback:
            self.stdout.write(self.style.WARNING("DRY RUN complete — transaction rolled back; database unchanged."))
            self._print_summary(counts)
            return

        self.stdout.write(self.style.SUCCESS("Demo data seeding complete! PostgreSQL updated safely."))
        self._print_summary(counts)
        self.stdout.write(f"  Demo password for newly created demo accounts: {DEMO_PASSWORD}")

    def _print_summary(self, counts):
        for k, v in counts.items():
            self.stdout.write(f"  {k:30s}: {v}")

    @transaction.atomic
    def _cleanup_demo(self):
        self.stdout.write(self.style.WARNING("Cleaning up ONLY DEMO-/demo_/LIC-DEMO- records..."))
        d_notif = UserNotification.objects.filter(title__startswith="[DEMO]").delete()[0]
        d_alert = SystemAlert.objects.filter(title__startswith="[DEMO]").delete()[0]
        d_cold = ColdChainLog.objects.filter(dispatch__transfer_request__request_number__startswith="TRF-DEMO-").delete()[0]
        d_disp = TransferDispatch.objects.filter(transfer_request__request_number__startswith="TRF-DEMO-").delete()[0]
        d_trf = BloodTransfer.objects.filter(request_number__startswith="TRF-DEMO-").delete()[0]
        d_short = ShortageReport.objects.filter(report_number__startswith="SHORT-DEMO-").delete()[0]
        d_surp = SurplusListing.objects.filter(blood_bank__license_number__startswith="LIC-DEMO-").delete()[0]
        d_disc = DiscardLog.objects.filter(blood_unit__unit_barcode__startswith="UNIT-DEMO-").delete()[0]
        d_tti = InfectiousTestRecord.objects.filter(blood_unit__unit_barcode__startswith="UNIT-DEMO-").delete()[0]
        d_unit = BloodUnit.objects.filter(unit_barcode__startswith="UNIT-DEMO-").delete()[0]
        d_req = BloodRequisition.objects.filter(requisition_number__startswith="REQ-DEMO-").delete()[0]
        d_don = DonationRecord.objects.filter(donation_number__startswith="DIN-DEMO-").delete()[0]
        d_appt = DonationAppointment.objects.filter(donor__national_id__startswith="NID-DEMO-").delete()[0]
        d_scr = HealthScreening.objects.filter(donor__national_id__startswith="NID-DEMO-").delete()[0]
        d_camp = DonationCamp.objects.filter(camp_name__startswith="[DEMO]").delete()[0]
        d_donor = Donor.objects.filter(national_id__startswith="NID-DEMO-").delete()[0]
        d_users = CustomUser.objects.filter(username__startswith="demo_").delete()[0]
        d_locs = BloodBankLocation.objects.filter(blood_bank__license_number__startswith="LIC-DEMO-").delete()[0]
        d_su = StorageUnit.objects.filter(unit_name__startswith="DEMO-").delete()[0]
        d_hosp = Hospital.objects.filter(license_number__startswith="LIC-DEMO-").delete()[0]
        d_bb = BloodBank.objects.filter(license_number__startswith="LIC-DEMO-").delete()[0]
        self.stdout.write(self.style.SUCCESS(
            f"Removed demo records: banks={d_bb}, hospitals={d_hosp}, users={d_users}, donors={d_donor}, "
            f"donations={d_don}, units={d_unit}, tti={d_tti}, discards={d_disc}, requisitions={d_req}, "
            f"transfers={d_trf}, dispatches={d_disp}, cold_logs={d_cold}, shortages={d_short}, "
            f"surplus={d_surp}, camps={d_camp}, screenings={d_scr}, appts={d_appt}, locations={d_locs}, "
            f"storage={d_su}, alerts={d_alert}, notifications={d_notif}"
        ))

    def _seed(self):
        rng = random.Random(20261228)
        now = datetime.now(timezone.utc)
        today = date.today()
        c = {
            "blood_types_created": 0,
            "components_created": 0,
            "blood_banks_created": 0,
            "locations_created": 0,
            "hospitals_created": 0,
            "storage_units_created": 0,
            "temp_logs_created": 0,
            "users_created": 0,
            "donors_created": 0,
            "camps_created": 0,
            "screenings_created": 0,
            "appointments_created": 0,
            "donations_created": 0,
            "blood_units_created": 0,
            "tti_panels_created": 0,
            "discards_created": 0,
            "requisitions_created": 0,
            "requisition_items_created": 0,
            "shortages_created": 0,
            "surplus_created": 0,
            "transfers_created": 0,
            "dispatches_created": 0,
            "cold_chain_logs_created": 0,
            "alerts_created": 0,
            "notifications_created": 0,
            "audit_summaries_created": 0,
            "transfer_metrics_created": 0,
        }

        # 1. Blood types & components
        for grp, abo, rh, dp, rp, dpl, rpl in BLOOD_TYPES_SPEC:
            _, created = BloodType.objects.get_or_create(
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
            if created:
                c["blood_types_created"] += 1

        comp_map = {}
        for code, name, shelf, tmin, tmax, agitate in COMPONENTS_SPEC:
            obj, created = BloodComponentType.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "shelf_life_days": shelf,
                    "storage_temp_min": tmin,
                    "storage_temp_max": tmax,
                    "requires_agitation": agitate,
                },
            )
            comp_map[code] = obj
            if created:
                c["components_created"] += 1

        # 2. Blood Banks & Locations
        banks = []
        for spec in DEMO_BLOOD_BANKS:
            bb, created = BloodBank.objects.get_or_create(
                license_number=spec["license_number"],
                defaults=spec,
            )
            banks.append(bb)
            if created:
                c["blood_banks_created"] += 1
            _, loc_created = BloodBankLocation.objects.get_or_create(
                blood_bank=bb,
                defaults={
                    "address_line": bb.address_line,
                    "city": bb.city,
                    "state": bb.state,
                    "postal_code": bb.postal_code,
                    "latitude": bb.latitude,
                    "longitude": bb.longitude,
                    "service_radius_km": 180,
                    "max_transit_time_hours": 24,
                },
            )
            if loc_created:
                c["locations_created"] += 1

        # 3. Hospitals
        hospitals = []
        for spec in DEMO_HOSPITALS:
            h, created = Hospital.objects.get_or_create(
                license_number=spec["license_number"],
                defaults=spec,
            )
            hospitals.append(h)
            if created:
                c["hospitals_created"] += 1

        # 4. Storage Units & Temp Logs (3 per bank = 15)
        storage_by_bank = {}
        su_templates = [
            ("Cooler-PRBC-01", Decimal("2.00"), Decimal("6.00"), 120, Decimal("4.10")),
            ("Freezer-FFP-01", Decimal("-30.00"), Decimal("-18.00"), 100, Decimal("-22.50")),
            ("Agitator-PLT-01", Decimal("20.00"), Decimal("24.00"), 60, Decimal("22.00")),
        ]
        for bb in banks:
            storage_by_bank[bb.id] = []
            for label, tmin, tmax, cap, sample_temp in su_templates:
                su, created = StorageUnit.objects.get_or_create(
                    blood_bank=bb,
                    unit_name=f"DEMO-{bb.city[:3].upper()}-{label}",
                    defaults={
                        "target_temp_min": tmin,
                        "target_temp_max": tmax,
                        "capacity_units": cap,
                        "is_operational": True,
                    },
                )
                storage_by_bank[bb.id].append(su)
                if created:
                    c["storage_units_created"] += 1
                    StorageTemperatureLog.objects.create(
                        storage_unit=su,
                        temperature_c=sample_temp,
                        is_excursion=False,
                        notes="Routine demo cold-chain verification",
                    )
                    c["temp_logs_created"] += 1

        # 5. Staff & Admin Users (preserve existing dev accounts!)
        def ensure_user(username, email, role, first, last, blood_bank=None, hospital=None):
            existing = CustomUser.objects.filter(username__iexact=username).first()
            if existing:
                return existing
            u = CustomUser.objects.create_user(
                username=username,
                email=email,
                password=DEMO_PASSWORD,
                first_name=first,
                last_name=last,
                role=role,
                blood_bank=blood_bank,
                hospital=hospital,
                is_active=True,
                is_verified=True,
                phone_number=f"+91-98{rng.randint(10000000, 99999999)}",
            )
            c["users_created"] += 1
            return u

        bank_admins = []
        bank_staff = []
        for idx, bb in enumerate(banks):
            slug = bb.city.lower()[:5]
            if idx == 0:
                admin = CustomUser.objects.filter(username="admin_apex").first() or ensure_user(
                    f"demo_admin_{slug}", f"admin.{slug}.{idx}@demo-bloodbank.org",
                    UserRole.BANK_ADMIN, "Apex", "Director", blood_bank=bb
                )
            else:
                admin = ensure_user(
                    f"demo_admin_{slug}_{idx}", f"admin.{slug}.{idx}@demo-bloodbank.org",
                    UserRole.BANK_ADMIN, FIRST_NAMES[idx], LAST_NAMES[idx], blood_bank=bb
                )
            bank_admins.append(admin)
            for s_idx in range(2):
                st = ensure_user(
                    f"demo_staff_{slug}_{idx}_{s_idx}",
                    f"staff.{slug}.{idx}.{s_idx}@demo-bloodbank.org",
                    UserRole.BANK_STAFF,
                    FIRST_NAMES[(idx * 3 + s_idx + 10) % len(FIRST_NAMES)],
                    LAST_NAMES[(idx * 2 + s_idx + 5) % len(LAST_NAMES)],
                    blood_bank=bb,
                )
                bank_staff.append(st)

        hospital_staff = []
        for idx, h in enumerate(hospitals):
            for s_idx in range(2):
                st = ensure_user(
                    f"demo_hosp_{idx}_{s_idx}",
                    f"hosp.{idx}.{s_idx}@demo-hospital.org",
                    UserRole.HOSPITAL_STAFF,
                    FIRST_NAMES[(idx * 2 + s_idx + 20) % len(FIRST_NAMES)],
                    LAST_NAMES[(idx * 3 + s_idx + 10) % len(LAST_NAMES)],
                    hospital=h,
                )
                hospital_staff.append(st)

        # 6. Donation Camps (2 per bank = 10)
        camps = []
        for idx, bb in enumerate(banks):
            for j in range(2):
                start = today - timedelta(days=30 - j * 35)
                camp, created = DonationCamp.objects.get_or_create(
                    blood_bank=bb,
                    camp_name=f"[DEMO] {bb.city} Community Drive #{j + 1}",
                    defaults={
                        "location_address": f"{bb.address_line}, {bb.city}",
                        "start_date": start,
                        "end_date": start + timedelta(days=2),
                        "organized_by": f"{bb.name} Outreach Team",
                    },
                )
                camps.append(camp)
                if created:
                    c["camps_created"] += 1

        # 7. Donors (120) + 10 linked donor login accounts + screenings + appointments
        donors = []
        donor_users = []
        for i in range(120):
            bb = banks[i % len(banks)]
            fn = FIRST_NAMES[i % len(FIRST_NAMES)]
            ln = LAST_NAMES[(i * 7) % len(LAST_NAMES)]
            bg = _weighted_choice(rng, BLOOD_GROUP_WEIGHTS)
            is_eligible = (i % 9 != 0)
            last_don = today - timedelta(days=rng.randint(20, 150)) if i % 2 == 0 else None
            linked_user = None
            if i < 10:
                linked_user = ensure_user(
                    f"demo_donor_{i + 1:02d}",
                    f"donor.{i + 1:02d}@demo-bloodbank.org",
                    UserRole.DONOR, fn, ln,
                )
                donor_users.append(linked_user)
            donor, created = Donor.objects.get_or_create(
                national_id=f"NID-DEMO-{i + 1:04d}",
                defaults={
                    "user": linked_user,
                    "first_name": fn,
                    "last_name": ln,
                    "date_of_birth": date(1975 + (i % 28), 1 + (i % 12), 1 + (i % 27)),
                    "gender": "M" if i % 2 == 0 else "F",
                    "blood_group": bg,
                    "registered_bank": bb,
                    "is_permanently_deferred": (i % 18 == 0),
                    "deferral_reason": "Permanent medical deferral (demo)" if (i % 18 == 0) else "",
                    "last_donation_date": last_don,
                },
            )
            donors.append(donor)
            if created:
                c["donors_created"] += 1

        # Screenings (1 per donor)
        for i, donor in enumerate(donors):
            if not HealthScreening.objects.filter(donor=donor).exists():
                HealthScreening.objects.create(
                    donor=donor,
                    screened_by=bank_staff[i % len(bank_staff)],
                    weight_kg=Decimal(str(rng.randint(52, 88))),
                    hemoglobin_g_dl=Decimal(str(round(rng.uniform(11.6, 15.8), 1))),
                    systolic_bp=rng.randint(108, 132),
                    diastolic_bp=rng.randint(68, 86),
                    pulse_rate=rng.randint(64, 92),
                    is_eligible=(not donor.is_permanently_deferred) and (i % 9 != 0),
                    notes="Demo pre-donation vital screening",
                )
                c["screenings_created"] += 1

        # Appointments (60 across statuses)
        appt_statuses = [
            AppointmentStatus.REQUESTED, AppointmentStatus.CONFIRMED,
            AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED,
            AppointmentStatus.REJECTED,
        ]
        for i in range(60):
            donor = donors[i % len(donors)]
            bb = donor.registered_bank or banks[i % len(banks)]
            sched = today + timedelta(days=(i % 21) - 10)
            st = appt_statuses[i % len(appt_statuses)]
            if not DonationAppointment.objects.filter(donor=donor, scheduled_date=sched).exists():
                DonationAppointment.objects.create(
                    donor=donor,
                    blood_bank=bb,
                    scheduled_date=sched,
                    preferred_slot=rng.choice(["09:00-11:00", "11:00-13:00", "14:00-16:00"]),
                    status=st,
                    notes="Scheduled via demo seed",
                    rejection_reason="Slot full" if st == AppointmentStatus.REJECTED else "",
                )
                c["appointments_created"] += 1

        # 8. Donations (360) + Blood Units (360) + TTI panels + Inventory sync
        status_choices = [
            (UnitStatus.AVAILABLE, 62),
            (UnitStatus.QUARANTINE, 12),
            (UnitStatus.RESERVED, 10),
            (UnitStatus.EXPIRED, 8),
            (UnitStatus.ISSUED_PATIENT, 5),
            (UnitStatus.DISCARDED_BIOHAZARD, 3),
        ]
        comp_codes = list(comp_map.keys())
        touched_keys = set()

        for i in range(360):
            donor = donors[i % len(donors)]
            bb = banks[i % len(banks)]
            camp = camps[i % len(camps)] if i % 3 == 0 else None
            comp_code = comp_codes[i % len(comp_codes)]
            comp = comp_map[comp_code]
            unit_status = _weighted_choice(rng, status_choices)
            if unit_status == UnitStatus.EXPIRED:
                coll_dt = now - timedelta(days=comp.shelf_life_days + rng.randint(2, 12))
            else:
                max_age = max(1, comp.shelf_life_days - 1)
                coll_dt = now - timedelta(days=rng.randint(1, min(35, max_age)))
            exp_dt = coll_dt + timedelta(days=comp.shelf_life_days)

            don_num = f"DIN-DEMO-{i + 1:05d}"
            don_rec, d_created = DonationRecord.objects.get_or_create(
                donation_number=don_num,
                defaults={
                    "donor": donor,
                    "blood_bank": bb,
                    "camp": camp,
                    "phlebotomist": bank_staff[i % len(bank_staff)],
                    "collection_date": coll_dt,
                    "volume_ml": 450 if comp_code == ComponentType.WHOLE_BLOOD else 300,
                    "donation_type": "VOLUNTARY" if i % 4 != 0 else "REPLACEMENT",
                },
            )
            if d_created:
                c["donations_created"] += 1

            barcode = f"UNIT-DEMO-{i + 1:05d}"
            su = storage_by_bank[bb.id][0 if comp_code in (ComponentType.PACKED_RED_BLOOD_CELLS, ComponentType.WHOLE_BLOOD) else (2 if comp_code == ComponentType.PLATELET_CONCENTRATE else 1)]
            unit, u_created = BloodUnit.objects.get_or_create(
                unit_barcode=barcode,
                defaults={
                    "donation_record": don_rec,
                    "blood_bank": bb,
                    "component_type": comp,
                    "blood_group": donor.blood_group,
                    "volume_ml": don_rec.volume_ml,
                    "collection_date": coll_dt,
                    "expiry_date": exp_dt,
                    "status": unit_status,
                    "storage_unit": su,
                },
            )
            if u_created:
                c["blood_units_created"] += 1
                touched_keys.add((bb, donor.blood_group, comp))

                if unit_status == UnitStatus.QUARANTINE:
                    InfectiousTestRecord.objects.create(
                        blood_unit=unit,
                        tested_by=bank_staff[i % len(bank_staff)],
                        hiv_test=TestResult.PENDING,
                        hbsag_test=TestResult.PENDING,
                        hcv_test=TestResult.PENDING,
                        syphilis_test=TestResult.PENDING,
                        malaria_test=TestResult.PENDING,
                        overall_safe=False,
                    )
                elif unit_status == UnitStatus.DISCARDED_BIOHAZARD:
                    InfectiousTestRecord.objects.create(
                        blood_unit=unit,
                        tested_by=bank_staff[i % len(bank_staff)],
                        hiv_test=TestResult.NON_REACTIVE,
                        hbsag_test=TestResult.REACTIVE,
                        hcv_test=TestResult.NON_REACTIVE,
                        syphilis_test=TestResult.NON_REACTIVE,
                        malaria_test=TestResult.NON_REACTIVE,
                        overall_safe=False,
                    )
                    DiscardLog.objects.create(
                        blood_unit=unit,
                        discarded_by=bank_admins[i % len(bank_admins)],
                        reason="Reactive TTI marker detected during mandatory screening",
                        disposal_method="BIOHAZARD_INCINERATION",
                    )
                    c["discards_created"] += 1
                else:
                    InfectiousTestRecord.objects.create(
                        blood_unit=unit,
                        tested_by=bank_staff[i % len(bank_staff)],
                        hiv_test=TestResult.NON_REACTIVE,
                        hbsag_test=TestResult.NON_REACTIVE,
                        hcv_test=TestResult.NON_REACTIVE,
                        syphilis_test=TestResult.NON_REACTIVE,
                        malaria_test=TestResult.NON_REACTIVE,
                        overall_safe=True,
                    )
                c["tti_panels_created"] += 1

        # Sync BloodInventory aggregates
        for bb_obj, bg, comp_obj in touched_keys:
            InventoryService.sync_inventory_aggregate(bb_obj, bg, comp_obj)

        # 9. Hospital Blood Requisitions (60)
        req_statuses = [
            RequisitionStatus.PENDING, RequisitionStatus.APPROVED,
            RequisitionStatus.PARTIALLY_ALLOCATED, RequisitionStatus.ALLOCATED,
            RequisitionStatus.DISPATCHED, RequisitionStatus.COMPLETED,
            RequisitionStatus.REJECTED, RequisitionStatus.CANCELLED,
        ]
        urgencies = [UrgencyLevel.ROUTINE, UrgencyLevel.URGENT, UrgencyLevel.EMERGENCY_CODE_RED]
        for i in range(60):
            h = hospitals[i % len(hospitals)]
            bb = banks[i % len(banks)]
            st = req_statuses[i % len(req_statuses)]
            urg = urgencies[i % len(urgencies)]
            req_num = f"REQ-DEMO-{i + 1:04d}"
            req, created = BloodRequisition.objects.get_or_create(
                requisition_number=req_num,
                defaults={
                    "hospital": h,
                    "target_blood_bank": bb,
                    "requested_by": hospital_staff[i % len(hospital_staff)],
                    "approved_by": bank_admins[i % len(bank_admins)] if st not in (RequisitionStatus.PENDING, RequisitionStatus.CANCELLED) else None,
                    "patient_token": f"PT-DEMO-{i + 1:04d}",
                    "urgency": urg,
                    "status": st,
                    "required_by": now + timedelta(hours=rng.randint(4, 72)),
                    "notes": "Demo hospital blood requisition",
                },
            )
            if created:
                c["requisitions_created"] += 1
                bg = _weighted_choice(rng, BLOOD_GROUP_WEIGHTS)
                comp = comp_map[comp_codes[i % len(comp_codes)]]
                units_req = rng.randint(1, 4)
                units_alloc = (
                    units_req if st in (RequisitionStatus.ALLOCATED, RequisitionStatus.DISPATCHED, RequisitionStatus.COMPLETED)
                    else (max(1, units_req - 1) if st == RequisitionStatus.PARTIALLY_ALLOCATED else 0)
                )
                RequisitionItem.objects.create(
                    requisition=req,
                    blood_group=bg,
                    component_type=comp,
                    units_requested=units_req,
                    units_allocated=units_alloc,
                )
                c["requisition_items_created"] += 1

        # 10. Shortages (6), Surplus Listings (8), Inter-Bank Transfers (24)
        shortages = []
        for i in range(6):
            bb = banks[i % len(banks)]
            comp = comp_map[ComponentType.PACKED_RED_BLOOD_CELLS]
            sr, created = ShortageReport.objects.get_or_create(
                report_number=f"SHORT-DEMO-{i + 1:03d}",
                defaults={
                    "blood_bank": bb,
                    "blood_group": BloodGroup.O_NEGATIVE if i % 2 == 0 else BloodGroup.AB_NEGATIVE,
                    "component_type": comp,
                    "units_needed": rng.randint(2, 6),
                    "urgency": UrgencyLevel.EMERGENCY_CODE_RED if i % 2 == 0 else UrgencyLevel.URGENT,
                    "reported_by": bank_admins[i % len(bank_admins)],
                    "is_active": i < 4,
                },
            )
            shortages.append(sr)
            if created:
                c["shortages_created"] += 1

        for i in range(8):
            bb = banks[(i + 1) % len(banks)]
            bg = [BloodGroup.O_POSITIVE, BloodGroup.A_POSITIVE, BloodGroup.B_POSITIVE, BloodGroup.O_NEGATIVE][i % 4]
            comp = comp_map[comp_codes[i % len(comp_codes)]]
            _, created = SurplusListing.objects.get_or_create(
                blood_bank=bb,
                blood_group=bg,
                component_type=comp,
                defaults={
                    "quantity_available": rng.randint(5, 20),
                    "earliest_expiry": now + timedelta(days=rng.randint(3, 18)),
                    "is_active": True,
                },
            )
            if created:
                c["surplus_created"] += 1

        trf_statuses = [
            TransferStatus.REQUESTED, TransferStatus.SUPPLIER_APPROVED,
            TransferStatus.SUPPLIER_REJECTED, TransferStatus.REQUESTER_CONFIRMED,
            TransferStatus.PACKAGED, TransferStatus.IN_TRANSIT,
            TransferStatus.DELIVERED_VERIFIED, TransferStatus.CANCELLED,
        ]
        for i in range(24):
            req_bank = banks[i % len(banks)]
            sup_bank = banks[(i + 1) % len(banks)]
            st = trf_statuses[i % len(trf_statuses)]
            units_req = rng.randint(1, 5)
            trf, created = BloodTransfer.objects.get_or_create(
                request_number=f"TRF-DEMO-{i + 1:04d}",
                defaults={
                    "requesting_bank": req_bank,
                    "supplying_bank": sup_bank,
                    "blood_group": BloodGroup.O_NEGATIVE if i % 4 == 0 else _weighted_choice(rng, BLOOD_GROUP_WEIGHTS),
                    "component_type": comp_map[ComponentType.PACKED_RED_BLOOD_CELLS if i % 2 == 0 else ComponentType.PLATELET_CONCENTRATE],
                    "units_requested": units_req,
                    "units_approved": units_req if st in (
                        TransferStatus.SUPPLIER_APPROVED, TransferStatus.REQUESTER_CONFIRMED,
                        TransferStatus.PACKAGED, TransferStatus.IN_TRANSIT, TransferStatus.DELIVERED_VERIFIED
                    ) else 0,
                    "priority": UrgencyLevel.EMERGENCY_CODE_RED if i % 3 == 0 else UrgencyLevel.URGENT,
                    "status": st,
                    "requester_officer": bank_admins[i % len(bank_admins)],
                    "supplier_officer": bank_admins[(i + 1) % len(bank_admins)] if st != TransferStatus.REQUESTED else None,
                    "clinical_justification": "Inter-bank shortage mitigation (demo scenario)",
                    "rejection_reason": "Insufficient local reserve" if st == TransferStatus.SUPPLIER_REJECTED else "",
                    "cancellation_reason": "Patient stabilized locally" if st == TransferStatus.CANCELLED else "",
                    "shortage_report": shortages[i % len(shortages)] if i < len(shortages) else None,
                },
            )
            if created:
                c["transfers_created"] += 1
                if st in (TransferStatus.IN_TRANSIT, TransferStatus.DELIVERED_VERIFIED):
                    is_plt = trf.component_type.code == ComponentType.PLATELET_CONCENTRATE
                    init_temp = Decimal("22.00") if is_plt else Decimal("4.20")
                    disp = TransferDispatch.objects.create(
                        transfer_request=trf,
                        shipping_container_code=f"COOLBOX-DEMO-{i + 1:03d}",
                        courier_service_name="MedEx ColdChain Logistics",
                        courier_contact="+91-98000-00100",
                        dispatch_temperature=init_temp,
                        arrival_temperature=(init_temp + Decimal("0.30")) if st == TransferStatus.DELIVERED_VERIFIED else None,
                        is_cold_chain_breached=False,
                        receiving_officer=bank_admins[i % len(bank_admins)] if st == TransferStatus.DELIVERED_VERIFIED else None,
                    )
                    c["dispatches_created"] += 1
                    for step in range(3):
                        ColdChainLog.objects.create(
                            dispatch=disp,
                            temperature_celsius=init_temp + Decimal(str(round(rng.uniform(-0.4, 0.5), 2))),
                            is_alert=False,
                        )
                        c["cold_chain_logs_created"] += 1

        # 11. System Alerts (20) & User Notifications (120)
        alert_specs = [
            (AlertSeverity.CRITICAL, "[DEMO] Low O- Reserve Alert", "O- PRBC reserve fell below 4 units."),
            (AlertSeverity.WARNING, "[DEMO] Units Expiring Within 5 Days", "Platelet units approaching shelf-life limit."),
            (AlertSeverity.INFO, "[DEMO] Transfer Verified", "Inter-bank shipment passed cold-chain verification."),
            (AlertSeverity.WARNING, "[DEMO] Elevated Requisition Volume", "Trauma center requests up 18% today."),
        ]
        for i in range(20):
            bb = banks[i % len(banks)]
            sev, title, msg = alert_specs[i % len(alert_specs)]
            full_title = f"{title} #{i + 1}"
            if not SystemAlert.objects.filter(blood_bank=bb, title=full_title).exists():
                SystemAlert.objects.create(
                    blood_bank=bb,
                    severity=sev,
                    title=full_title,
                    message=msg,
                    is_resolved=(i % 3 == 0),
                )
                c["alerts_created"] += 1

        all_recipients = bank_admins + bank_staff + hospital_staff + donor_users
        notif_templates = [
            (NotificationCategory.INVENTORY_LOW, AlertSeverity.WARNING, "[DEMO] Low Stock Advisory", "Please review regional O- inventory levels.", "BloodUnit"),
            (NotificationCategory.REQUISITION, AlertSeverity.INFO, "[DEMO] Requisition Status Update", "A blood requisition changed status.", "BloodRequisition"),
            (NotificationCategory.TRANSFER, AlertSeverity.INFO, "[DEMO] Inter-Bank Transfer Update", "Transfer handshake advanced to next stage.", "BloodTransfer"),
            (NotificationCategory.APPOINTMENT, AlertSeverity.INFO, "[DEMO] Donation Appointment Reminder", "Upcoming blood donation appointment confirmed.", "DonationAppointment"),
            (NotificationCategory.EXPIRING, AlertSeverity.WARNING, "[DEMO] Expiry Watch", "Review units expiring within 5 days.", "BloodUnit"),
            (NotificationCategory.ADMIN, AlertSeverity.INFO, "[DEMO] Federated Model Update", "Latest FedAvg global checkpoint summary available.", "CustomUser"),
        ]
        for i in range(120):
            recip = all_recipients[i % len(all_recipients)]
            cat, sev, title, msg, rel_type = notif_templates[i % len(notif_templates)]
            full_title = f"{title} #{i + 1}"
            if not UserNotification.objects.filter(recipient=recip, title=full_title).exists():
                is_read = (i % 2 == 0)
                UserNotification.objects.create(
                    recipient=recip,
                    blood_bank=recip.blood_bank,
                    category=cat,
                    severity=sev,
                    title=full_title,
                    message=msg,
                    related_object_type=rel_type,
                    is_read=is_read,
                    read_at=now - timedelta(hours=rng.randint(1, 24)) if is_read else None,
                )
                c["notifications_created"] += 1

        # 12. Historical Analytics Summaries (30 days per bank + transfer metrics)
        for day_offset in range(30):
            d = today - timedelta(days=day_offset)
            for bb in banks:
                _, created = InventoryAuditSummary.objects.get_or_create(
                    blood_bank=bb,
                    date=d,
                    defaults={
                        "total_units_in_stock": rng.randint(45, 95),
                        "units_collected": rng.randint(6, 20),
                        "units_issued": rng.randint(5, 18),
                        "units_expired": rng.randint(0, 4),
                        "units_transferred": rng.randint(0, 5),
                    },
                )
                if created:
                    c["audit_summaries_created"] += 1
            _, tm_created = TransferMetric.objects.get_or_create(
                date=d,
                defaults={
                    "total_transfers_completed": rng.randint(0, 2),
                    "units_moved": rng.randint(0, 8),
                    "average_transit_hours": Decimal(str(round(rng.uniform(2.5, 9.5), 1))),
                    "cold_chain_breaches_detected": 0,
                    "estimated_wastage_prevented_units": rng.randint(0, 4),
                },
            )
            if tm_created:
                c["transfer_metrics_created"] += 1

        return c
