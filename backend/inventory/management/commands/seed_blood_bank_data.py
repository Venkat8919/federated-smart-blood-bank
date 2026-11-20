"""
Django Management Command to populate realistic clinical seed data for
Federated Smart Blood Bank.
"""

from datetime import datetime, date, timedelta, timezone
from django.core.management.base import BaseCommand
from django.db import transaction

from common.models import (
    UserRole, BloodGroup, ComponentType, UnitStatus,
    TestResult, UrgencyLevel, RequisitionStatus
)
from users.models import CustomUser
from users.services import UserService
from hospitals.models import BloodBank, Hospital, StorageUnit
from donors.models import Donor, HealthScreening
from donations.models import DonationCamp, DonationRecord
from inventory.models import (
    BloodType, BloodComponentType, BloodUnit, BloodInventory,
    InfectiousTestRecord, DiscardLog
)
from inventory.services import InventoryService
from blood_requests.models import BloodRequisition, RequisitionItem
from blood_requests.services import RequisitionService


class Command(BaseCommand):
    help = "Seeds database with realistic healthcare facilities, users, inventory, and requisitions."

    @transaction.atomic
    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Beginning database seeding..."))

        # ----------------------------------------------------------------------
        # 1. Blood Types
        # ----------------------------------------------------------------------
        blood_types_data = [
            {
                "group": BloodGroup.O_NEGATIVE,
                "abo_type": "O",
                "rh_factor": "NEGATIVE",
                "can_donate_prbc_to": [
                    BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE,
                    BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE,
                    BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE,
                    BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE
                ],
                "can_receive_prbc_from": [BloodGroup.O_NEGATIVE],
                "can_donate_plasma_to": [BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE],
                "can_receive_plasma_from": [
                    BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE,
                    BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE,
                    BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE,
                    BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE
                ]
            },
            {
                "group": BloodGroup.O_POSITIVE,
                "abo_type": "O",
                "rh_factor": "POSITIVE",
                "can_donate_prbc_to": [
                    BloodGroup.O_POSITIVE, BloodGroup.A_POSITIVE,
                    BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE
                ],
                "can_receive_prbc_from": [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
                "can_donate_plasma_to": [BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE],
                "can_receive_plasma_from": [
                    BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE,
                    BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE,
                    BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE,
                    BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE
                ]
            },
            {
                "group": BloodGroup.A_NEGATIVE,
                "abo_type": "A",
                "rh_factor": "NEGATIVE",
                "can_donate_prbc_to": [
                    BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE,
                    BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE
                ],
                "can_receive_prbc_from": [BloodGroup.A_NEGATIVE, BloodGroup.O_NEGATIVE],
                "can_donate_plasma_to": [
                    BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE,
                    BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE
                ],
                "can_receive_plasma_from": [BloodGroup.A_NEGATIVE, BloodGroup.AB_NEGATIVE]
            },
            {
                "group": BloodGroup.A_POSITIVE,
                "abo_type": "A",
                "rh_factor": "POSITIVE",
                "can_donate_prbc_to": [BloodGroup.A_POSITIVE, BloodGroup.AB_POSITIVE],
                "can_receive_prbc_from": [
                    BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE,
                    BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE
                ],
                "can_donate_plasma_to": [BloodGroup.A_POSITIVE, BloodGroup.O_POSITIVE],
                "can_receive_plasma_from": [BloodGroup.A_POSITIVE, BloodGroup.AB_POSITIVE]
            },
            {
                "group": BloodGroup.B_NEGATIVE,
                "abo_type": "B",
                "rh_factor": "NEGATIVE",
                "can_donate_prbc_to": [
                    BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE,
                    BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE
                ],
                "can_receive_prbc_from": [BloodGroup.B_NEGATIVE, BloodGroup.O_NEGATIVE],
                "can_donate_plasma_to": [
                    BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE,
                    BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE
                ],
                "can_receive_plasma_from": [BloodGroup.B_NEGATIVE, BloodGroup.AB_NEGATIVE]
            },
            {
                "group": BloodGroup.B_POSITIVE,
                "abo_type": "B",
                "rh_factor": "POSITIVE",
                "can_donate_prbc_to": [BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE],
                "can_receive_prbc_from": [
                    BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE,
                    BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE
                ],
                "can_donate_plasma_to": [BloodGroup.B_POSITIVE, BloodGroup.O_POSITIVE],
                "can_receive_plasma_from": [BloodGroup.B_POSITIVE, BloodGroup.AB_POSITIVE]
            },
            {
                "group": BloodGroup.AB_NEGATIVE,
                "abo_type": "AB",
                "rh_factor": "NEGATIVE",
                "can_donate_prbc_to": [BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE],
                "can_receive_prbc_from": [
                    BloodGroup.AB_NEGATIVE, BloodGroup.A_NEGATIVE,
                    BloodGroup.B_NEGATIVE, BloodGroup.O_NEGATIVE
                ],
                "can_donate_plasma_to": [
                    BloodGroup.AB_NEGATIVE, BloodGroup.AB_POSITIVE,
                    BloodGroup.A_NEGATIVE, BloodGroup.A_POSITIVE,
                    BloodGroup.B_NEGATIVE, BloodGroup.B_POSITIVE,
                    BloodGroup.O_NEGATIVE, BloodGroup.O_POSITIVE
                ],
                "can_receive_plasma_from": [BloodGroup.AB_NEGATIVE]
            },
            {
                "group": BloodGroup.AB_POSITIVE,
                "abo_type": "AB",
                "rh_factor": "POSITIVE",
                "can_donate_prbc_to": [BloodGroup.AB_POSITIVE],
                "can_receive_prbc_from": [
                    BloodGroup.AB_POSITIVE, BloodGroup.AB_NEGATIVE,
                    BloodGroup.A_POSITIVE, BloodGroup.A_NEGATIVE,
                    BloodGroup.B_POSITIVE, BloodGroup.B_NEGATIVE,
                    BloodGroup.O_POSITIVE, BloodGroup.O_NEGATIVE
                ],
                "can_donate_plasma_to": [
                    BloodGroup.AB_POSITIVE, BloodGroup.A_POSITIVE,
                    BloodGroup.B_POSITIVE, BloodGroup.O_POSITIVE
                ],
                "can_receive_plasma_from": [BloodGroup.AB_POSITIVE]
            },
        ]
        for bt in blood_types_data:
            BloodType.objects.update_or_create(group=bt["group"], defaults=bt)
        self.stdout.write("  [OK] Seeded 8 Blood Types with clinical compatibility rules.")

        # ----------------------------------------------------------------------
        # 2. Blood Components
        # ----------------------------------------------------------------------
        components = [
            {"code": ComponentType.WHOLE_BLOOD, "name": "Whole Blood", "shelf_life_days": 35, "storage_temp_min": 2.0, "storage_temp_max": 6.0, "requires_agitation": False},
            {"code": ComponentType.PACKED_RED_BLOOD_CELLS, "name": "Packed Red Blood Cells (PRBC)", "shelf_life_days": 42, "storage_temp_min": 2.0, "storage_temp_max": 6.0, "requires_agitation": False},
            {"code": ComponentType.FRESH_FROZEN_PLASMA, "name": "Fresh Frozen Plasma (FFP)", "shelf_life_days": 365, "storage_temp_min": -40.0, "storage_temp_max": -18.0, "requires_agitation": False},
            {"code": ComponentType.PLATELET_CONCENTRATE, "name": "Platelet Concentrate", "shelf_life_days": 5, "storage_temp_min": 20.0, "storage_temp_max": 24.0, "requires_agitation": True},
            {"code": ComponentType.CRYOPRECIPITATE, "name": "Cryoprecipitate", "shelf_life_days": 365, "storage_temp_min": -40.0, "storage_temp_max": -18.0, "requires_agitation": False},
        ]
        comp_map = {}
        for c in components:
            obj, _ = BloodComponentType.objects.update_or_create(code=c["code"], defaults=c)
            comp_map[c["code"]] = obj
        self.stdout.write("  [OK] Seeded 5 Blood Components.")

        # ----------------------------------------------------------------------
        # 3. Facilities (Blood Banks & Hospitals)
        # ----------------------------------------------------------------------
        bank_1, _ = BloodBank.objects.update_or_create(
            license_number="LIC-KA-BLR-001",
            defaults={
                "name": "Apex Regional Blood Center",
                "contact_email": "apex.blr@smartbloodbank.org",
                "contact_phone": "+91-80-22221111",
                "address_line": "Victoria Hospital Campus, Fort Road",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postal_code": "560002",
                "latitude": 12.9620,
                "longitude": 77.5750,
                "is_active": True,
            }
        )

        bank_2, _ = BloodBank.objects.update_or_create(
            license_number="LIC-KA-MYS-002",
            defaults={
                "name": "Horizon Blood Services",
                "contact_email": "horizon.mys@smartbloodbank.org",
                "contact_phone": "+91-821-2555333",
                "address_line": "K.R. Hospital Road, Mandi Mohalla",
                "city": "Mysuru",
                "state": "Karnataka",
                "postal_code": "570001",
                "latitude": 12.3160,
                "longitude": 76.6500,
                "is_active": True,
            }
        )

        hosp_1, _ = Hospital.objects.update_or_create(
            license_number="HOSP-KA-BLR-099",
            defaults={
                "name": "Victoria Memorial Trauma Hospital",
                "trauma_level": 1,
                "latitude": 12.9630,
                "longitude": 77.5760,
                "contact_phone": "+91-80-22229999",
                "address_line": "Fort Road, City Market, Bengaluru",
                "is_active": True,
            }
        )

        hosp_2, _ = Hospital.objects.update_or_create(
            license_number="HOSP-KA-MYS-088",
            defaults={
                "name": "Apollo Multispecialty Hospital",
                "trauma_level": 2,
                "latitude": 12.3200,
                "longitude": 76.6600,
                "contact_phone": "+91-821-2567890",
                "address_line": "Adichunchanagiri Road, Kuvempunagar, Mysuru",
                "is_active": True,
            }
        )

        # Storage Units
        su_cooler_1, _ = StorageUnit.objects.update_or_create(
            blood_bank=bank_1,
            unit_name="Walk-in Cooler A (PRBC)",
            defaults={"target_temp_min": 2.0, "target_temp_max": 6.0, "capacity_units": 800, "is_operational": True}
        )
        su_agitator_1, _ = StorageUnit.objects.update_or_create(
            blood_bank=bank_1,
            unit_name="Platelet Agitator Alpha",
            defaults={"target_temp_min": 20.0, "target_temp_max": 24.0, "capacity_units": 150, "is_operational": True}
        )
        su_freezer_1, _ = StorageUnit.objects.update_or_create(
            blood_bank=bank_1,
            unit_name="Ultra-Low Freezer 1 (FFP)",
            defaults={"target_temp_min": -40.0, "target_temp_max": -20.0, "capacity_units": 400, "is_operational": True}
        )

        self.stdout.write("  [OK] Seeded Blood Banks, Hospitals, and Storage Units.")

        # ----------------------------------------------------------------------
        # 4. Users (All 4 Core Roles)
        # ----------------------------------------------------------------------
        def get_or_create_user(username, email, role, bank=None, hosp=None):
            user = CustomUser.objects.filter(username=username).first()
            if not user:
                user = UserService.register_user(
                    username=username,
                    email=email,
                    password="Password@123!",
                    role=role,
                    blood_bank=bank,
                    hospital=hosp,
                    is_verified=True
                )
            return user

        sysadmin = get_or_create_user("admin_system", "system.admin@smartbloodbank.org", UserRole.SYSTEM_ADMIN)
        bank_admin_1 = get_or_create_user("admin_apex", "director.apex@smartbloodbank.org", UserRole.BANK_ADMIN, bank=bank_1)
        bank_admin_2 = get_or_create_user("admin_horizon", "director.horizon@smartbloodbank.org", UserRole.BANK_ADMIN, bank=bank_2)
        bank_staff_1 = get_or_create_user("tech_vikram", "vikram.lab@smartbloodbank.org", UserRole.BANK_STAFF, bank=bank_1)
        hosp_staff_1 = get_or_create_user("nurse_priya", "priya.icu@victoriahospital.org", UserRole.HOSPITAL_STAFF, hosp=hosp_1)

        self.stdout.write("  [OK] Seeded Users across all 4 roles (System Admin, Bank Admin, Bank Staff, Hospital Staff).")

        # ----------------------------------------------------------------------
        # 5. Donors & Health Screenings
        # ----------------------------------------------------------------------
        donors_data = [
            ("Anand", "Rao", "IND-DONOR-001", date(1992, 4, 12), "MALE", BloodGroup.O_NEGATIVE),
            ("Deepa", "Nair", "IND-DONOR-002", date(1996, 7, 24), "FEMALE", BloodGroup.O_POSITIVE),
            ("Suresh", "Kumar", "IND-DONOR-003", date(1989, 11, 5), "MALE", BloodGroup.A_POSITIVE),
            ("Kavita", "Reddy", "IND-DONOR-004", date(1994, 2, 18), "FEMALE", BloodGroup.B_POSITIVE),
            ("Mohammed", "Tariq", "IND-DONOR-005", date(1990, 9, 30), "MALE", BloodGroup.AB_POSITIVE),
        ]
        created_donors = []
        for fn, ln, nid, dob, gen, bg in donors_data:
            donor, _ = Donor.objects.update_or_create(
                national_id=nid,
                defaults={
                    "first_name": fn,
                    "last_name": ln,
                    "date_of_birth": dob,
                    "gender": gen,
                    "blood_group": bg,
                    "last_donation_date": date.today() - timedelta(days=90),
                    "is_permanently_deferred": False,
                }
            )
            created_donors.append(donor)
            HealthScreening.objects.get_or_create(
                donor=donor,
                defaults={
                    "screened_by": bank_staff_1,
                    "weight_kg": 68.5,
                    "hemoglobin_g_dl": 14.2,
                    "systolic_bp": 120,
                    "diastolic_bp": 80,
                    "pulse_rate": 72,
                    "is_eligible": True,
                    "notes": "Healthy voluntary donor. Vitals normal."
                }
            )

        self.stdout.write("  [OK] Seeded Donors and Health Screenings.")

        # ----------------------------------------------------------------------
        # 6. Donation Camps & Phlebotomy Intake
        # ----------------------------------------------------------------------
        camp, _ = DonationCamp.objects.update_or_create(
            blood_bank=bank_1,
            camp_name="Tech City Voluntary Blood Drive 2026",
            defaults={
                "location_address": "Electronic City Phase 1 Campus, Bengaluru",
                "start_date": date.today() - timedelta(days=5),
                "end_date": date.today() - timedelta(days=3),
                "target_units": 150,
                "organized_by": "Rotary Club Bangalore",
                "is_completed": True,
            }
        )

        donations = []
        for i, donor in enumerate(created_donors):
            din = f"DIN-2026-BLR-{1000 + i}"
            don_rec, _ = DonationRecord.objects.update_or_create(
                donation_number=din,
                defaults={
                    "donor": donor,
                    "blood_bank": bank_1,
                    "camp": camp,
                    "phlebotomist": bank_staff_1,
                    "volume_ml": 450,
                    "donation_type": "VOLUNTARY",
                }
            )
            donations.append(don_rec)

        self.stdout.write("  [OK] Seeded Donation Camp and Phlebotomy records.")

        # ----------------------------------------------------------------------
        # 7. Blood Units, TTI Tests & Real-Time BloodInventory Aggregates
        # ----------------------------------------------------------------------
        now = datetime.now(timezone.utc)
        units_configs = [
            # Available PRBC Units
            ("BAG-PRBC-O-NEG-01", donations[0], bank_1, comp_map[ComponentType.PACKED_RED_BLOOD_CELLS], BloodGroup.O_NEGATIVE, 300, su_cooler_1, UnitStatus.AVAILABLE, now - timedelta(days=2), now + timedelta(days=40)),
            ("BAG-PRBC-O-POS-02", donations[1], bank_1, comp_map[ComponentType.PACKED_RED_BLOOD_CELLS], BloodGroup.O_POSITIVE, 300, su_cooler_1, UnitStatus.AVAILABLE, now - timedelta(days=4), now + timedelta(days=38)),
            ("BAG-PRBC-A-POS-03", donations[2], bank_1, comp_map[ComponentType.PACKED_RED_BLOOD_CELLS], BloodGroup.A_POSITIVE, 300, su_cooler_1, UnitStatus.AVAILABLE, now - timedelta(days=6), now + timedelta(days=36)),
            ("BAG-PRBC-B-POS-04", donations[3], bank_1, comp_map[ComponentType.PACKED_RED_BLOOD_CELLS], BloodGroup.B_POSITIVE, 300, su_cooler_1, UnitStatus.AVAILABLE, now - timedelta(days=3), now + timedelta(days=39)),
            # Platelet Unit nearing expiry (3 days old of 5-day lifespan)
            ("BAG-PLT-B-POS-05", donations[3], bank_1, comp_map[ComponentType.PLATELET_CONCENTRATE], BloodGroup.B_POSITIVE, 250, su_agitator_1, UnitStatus.AVAILABLE, now - timedelta(days=3), now + timedelta(days=2)),
            # FFP Unit
            ("BAG-FFP-AB-POS-06", donations[4], bank_1, comp_map[ComponentType.FRESH_FROZEN_PLASMA], BloodGroup.AB_POSITIVE, 200, su_freezer_1, UnitStatus.AVAILABLE, now - timedelta(days=10), now + timedelta(days=355)),
            # Quarantine Unit awaiting TTI
            ("BAG-QUAR-O-NEG-07", donations[0], bank_1, comp_map[ComponentType.PACKED_RED_BLOOD_CELLS], BloodGroup.O_NEGATIVE, 300, su_cooler_1, UnitStatus.QUARANTINE, now - timedelta(hours=6), now + timedelta(days=42)),
            # Expired Unit
            ("BAG-EXP-A-POS-08", donations[2], bank_1, comp_map[ComponentType.PACKED_RED_BLOOD_CELLS], BloodGroup.A_POSITIVE, 300, su_cooler_1, UnitStatus.EXPIRED, now - timedelta(days=45), now - timedelta(days=3)),
        ]

        for u_bar, don, b_bank, comp, bg, vol, su, st, col_d, exp_d in units_configs:
            u, _ = BloodUnit.objects.update_or_create(
                unit_barcode=u_bar,
                defaults={
                    "donation_record": don,
                    "blood_bank": b_bank,
                    "component_type": comp,
                    "blood_group": bg,
                    "volume_ml": vol,
                    "storage_unit": su,
                    "status": st,
                    "collection_date": col_d,
                    "expiry_date": exp_d,
                }
            )

            # TTI Tests
            is_safe = st in [UnitStatus.AVAILABLE, UnitStatus.RESERVED, UnitStatus.EXPIRED]
            InfectiousTestRecord.objects.update_or_create(
                blood_unit=u,
                defaults={
                    "tested_by": bank_staff_1,
                    "hiv_test": TestResult.NON_REACTIVE if is_safe else TestResult.PENDING,
                    "hbsag_test": TestResult.NON_REACTIVE if is_safe else TestResult.PENDING,
                    "hcv_test": TestResult.NON_REACTIVE if is_safe else TestResult.PENDING,
                    "syphilis_test": TestResult.NON_REACTIVE if is_safe else TestResult.PENDING,
                    "malaria_test": TestResult.NON_REACTIVE if is_safe else TestResult.PENDING,
                    "overall_safe": is_safe,
                }
            )

            # Sync aggregate inventory
            InventoryService.sync_inventory_aggregate(b_bank, bg, comp)

        self.stdout.write("  [OK] Seeded Blood Units with TTI test panels and synchronized BloodInventory.")

        # ----------------------------------------------------------------------
        # 8. Blood Requisitions & Clinical Allocations
        # ----------------------------------------------------------------------
        req, _ = BloodRequisition.objects.update_or_create(
            requisition_number="REQ-2026-VIC-0001",
            defaults={
                "hospital": hosp_1,
                "target_blood_bank": bank_1,
                "requested_by": hosp_staff_1,
                "patient_token": "PT-TRAUMA-BENGALURU-8891",
                "urgency": UrgencyLevel.EMERGENCY_CODE_RED,
                "status": RequisitionStatus.PENDING,
                "required_by": now + timedelta(hours=3),
            }
        )
        item, _ = RequisitionItem.objects.update_or_create(
            requisition=req,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=comp_map[ComponentType.PACKED_RED_BLOOD_CELLS],
            defaults={"units_requested": 1}
        )

        # Allocate 1 unit using RequisitionService
        avail_o_neg = BloodUnit.objects.filter(
            blood_bank=bank_1,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=comp_map[ComponentType.PACKED_RED_BLOOD_CELLS],
            status=UnitStatus.AVAILABLE
        ).first()

        if avail_o_neg and item.units_allocated == 0:
            RequisitionService.allocate_unit_to_item(
                item=item,
                unit=avail_o_neg,
                allocated_by=bank_staff_1
            )

        self.stdout.write("  [OK] Seeded Hospital Blood Requisition and executed atomic allocation.")
        self.stdout.write(self.style.SUCCESS("Database seeding completed successfully!"))
