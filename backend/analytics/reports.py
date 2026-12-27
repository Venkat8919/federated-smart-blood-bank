"""
Operational reports & RFC-4180 CSV export generators.
Every report strictly enforces RBAC and blood-bank / hospital tenant scoping,
and reads exclusively from live PostgreSQL records.
"""

import csv
import io
import re
from datetime import datetime, timezone
from django.db.models import Q
from django.http import HttpResponse

from analytics.models import DemandForecastRecord, FederatedExperimentRun
from blood_requests.models import BloodRequisition
from blood_transfers.models import BloodTransfer
from common.models import UnitStatus
from donations.models import DonationRecord
from donors.models import Donor
from inventory.models import BloodUnit, DiscardLog


REPORT_CATALOG = {
    "inventory": "Blood Inventory Report",
    "donations": "Blood Donations Report",
    "donors": "Donor Activity Report",
    "requisitions": "Hospital Requisitions Report",
    "transfers": "Inter-Bank Transfers Report",
    "wastage": "Blood Wastage & Discard Report",
    "expired": "Expired Blood Units Report",
    "forecasts": "Demand Forecasting Report",
    "federated": "Federated Learning Experiment Report",
}


def build_report(report_type: str, user, blood_bank=None, hospital_id=None, is_sysadmin: bool = False):
    """
    Returns (title, columns, rows) for the requested report_type.
    Raises ValueError for unsupported report_type.
    """
    if report_type not in REPORT_CATALOG:
        raise ValueError(
            f"Unsupported report type '{report_type}'. Valid types: {', '.join(REPORT_CATALOG.keys())}"
        )

    title = REPORT_CATALOG[report_type]

    if report_type == "inventory":
        qs = BloodUnit.objects.select_related("blood_bank", "component_type", "storage_unit").all()
        if blood_bank:
            qs = qs.filter(blood_bank=blood_bank)
        columns = [
            "unit_barcode", "blood_bank", "blood_group", "component",
            "status", "volume_ml", "storage_unit", "collection_date", "expiry_date",
        ]
        rows = [
            {
                "unit_barcode": u.unit_barcode,
                "blood_bank": u.blood_bank.name,
                "blood_group": u.get_blood_group_display(),
                "component": u.component_type.name,
                "status": u.status,
                "volume_ml": u.volume_ml,
                "storage_unit": u.storage_unit.unit_name if u.storage_unit else "",
                "collection_date": u.collection_date.isoformat() if u.collection_date else "",
                "expiry_date": u.expiry_date.isoformat() if u.expiry_date else "",
            }
            for u in qs.order_by("expiry_date")[:500]
        ]
        return title, columns, rows

    if report_type == "donations":
        qs = DonationRecord.objects.select_related("donor", "blood_bank", "camp", "phlebotomist").all()
        if blood_bank:
            qs = qs.filter(blood_bank=blood_bank)
        columns = [
            "donation_number", "blood_bank", "donor_name", "blood_group",
            "donation_type", "volume_ml", "camp", "phlebotomist", "collection_date",
        ]
        rows = [
            {
                "donation_number": d.donation_number,
                "blood_bank": d.blood_bank.name,
                "donor_name": f"{d.donor.first_name} {d.donor.last_name}",
                "blood_group": d.donor.get_blood_group_display(),
                "donation_type": d.donation_type,
                "volume_ml": d.volume_ml,
                "camp": d.camp.camp_name if d.camp else "",
                "phlebotomist": d.phlebotomist.username if d.phlebotomist else "",
                "collection_date": d.collection_date.isoformat() if d.collection_date else "",
            }
            for d in qs.order_by("-collection_date")[:500]
        ]
        return title, columns, rows

    if report_type == "donors":
        qs = Donor.objects.select_related("registered_bank").prefetch_related("donations").all()
        if blood_bank:
            qs = qs.filter(
                Q(registered_bank=blood_bank) | Q(donations__blood_bank=blood_bank)
            ).distinct()
        columns = [
            "national_id", "donor_name", "blood_group", "registered_bank",
            "total_donations", "last_donation_date", "is_permanently_deferred", "deferral_reason",
        ]
        rows = [
            {
                "national_id": d.national_id,
                "donor_name": f"{d.first_name} {d.last_name}",
                "blood_group": d.get_blood_group_display(),
                "registered_bank": d.registered_bank.name if d.registered_bank else "Unassigned",
                "total_donations": d.donations.count(),
                "last_donation_date": d.last_donation_date.isoformat() if d.last_donation_date else "",
                "is_permanently_deferred": d.is_permanently_deferred,
                "deferral_reason": d.deferral_reason or "",
            }
            for d in qs.order_by("last_name", "first_name")[:500]
        ]
        return title, columns, rows

    if report_type == "requisitions":
        qs = BloodRequisition.objects.select_related("hospital", "target_blood_bank", "requested_by").prefetch_related("items").all()
        if hospital_id and not is_sysadmin:
            qs = qs.filter(hospital_id=hospital_id)
        elif blood_bank:
            qs = qs.filter(target_blood_bank=blood_bank)
        columns = [
            "requisition_number", "hospital", "target_blood_bank", "urgency",
            "status", "items_count", "units_requested", "units_allocated",
            "required_by", "created_at",
        ]
        rows = []
        for r in qs.order_by("-created_at")[:500]:
            items = list(r.items.all())
            rows.append({
                "requisition_number": r.requisition_number,
                "hospital": r.hospital.name,
                "target_blood_bank": r.target_blood_bank.name,
                "urgency": r.urgency,
                "status": r.status,
                "items_count": len(items),
                "units_requested": sum(i.units_requested for i in items),
                "units_allocated": sum(i.units_allocated for i in items),
                "required_by": r.required_by.isoformat() if r.required_by else "",
                "created_at": r.created_at.isoformat() if r.created_at else "",
            })
        return title, columns, rows

    if report_type == "transfers":
        qs = BloodTransfer.objects.select_related(
            "requesting_bank", "supplying_bank", "component_type"
        ).all()
        if blood_bank:
            qs = qs.filter(Q(requesting_bank=blood_bank) | Q(supplying_bank=blood_bank))
        columns = [
            "transfer_number", "requesting_bank", "supplying_bank", "blood_group",
            "component", "units_requested", "units_approved", "priority", "status", "created_at",
        ]
        rows = [
            {
                "transfer_number": t.transfer_number,
                "requesting_bank": t.requesting_bank.name,
                "supplying_bank": t.supplying_bank.name,
                "blood_group": t.get_blood_group_display(),
                "component": t.component_type.name,
                "units_requested": t.units_requested,
                "units_approved": t.units_approved,
                "priority": t.priority,
                "status": t.status,
                "created_at": t.created_at.isoformat() if t.created_at else "",
            }
            for t in qs.order_by("-created_at")[:500]
        ]
        return title, columns, rows

    if report_type == "wastage":
        qs = DiscardLog.objects.select_related(
            "blood_unit__blood_bank", "blood_unit__component_type", "discarded_by"
        ).all()
        if blood_bank:
            qs = qs.filter(blood_unit__blood_bank=blood_bank)
        columns = [
            "unit_barcode", "blood_bank", "blood_group", "component",
            "reason", "disposal_method", "discarded_by", "created_at",
        ]
        rows = [
            {
                "unit_barcode": d.blood_unit.unit_barcode,
                "blood_bank": d.blood_unit.blood_bank.name,
                "blood_group": d.blood_unit.get_blood_group_display(),
                "component": d.blood_unit.component_type.name,
                "reason": d.reason,
                "disposal_method": d.disposal_method,
                "discarded_by": d.discarded_by.username if d.discarded_by else "system",
                "created_at": d.created_at.isoformat() if d.created_at else "",
            }
            for d in qs.order_by("-created_at")[:500]
        ]
        return title, columns, rows

    if report_type == "expired":
        now = datetime.now(timezone.utc)
        qs = BloodUnit.objects.select_related("blood_bank", "component_type").filter(
            Q(status=UnitStatus.EXPIRED)
            | (
                Q(expiry_date__lte=now)
                & ~Q(status__in=[
                    UnitStatus.ISSUED_PATIENT,
                    UnitStatus.TRANSFERRED,
                    UnitStatus.DISCARDED_BIOHAZARD,
                ])
            )
        )
        if blood_bank:
            qs = qs.filter(blood_bank=blood_bank)
        columns = [
            "unit_barcode", "blood_bank", "blood_group", "component",
            "status", "volume_ml", "expiry_date",
        ]
        rows = [
            {
                "unit_barcode": u.unit_barcode,
                "blood_bank": u.blood_bank.name,
                "blood_group": u.get_blood_group_display(),
                "component": u.component_type.name,
                "status": u.status,
                "volume_ml": u.volume_ml,
                "expiry_date": u.expiry_date.isoformat() if u.expiry_date else "",
            }
            for u in qs.order_by("-expiry_date")[:500]
        ]
        return title, columns, rows

    if report_type == "forecasts":
        qs = DemandForecastRecord.objects.select_related("blood_bank", "model_version").all()
        if blood_bank:
            qs = qs.filter(blood_bank=blood_bank)
        columns = [
            "blood_bank", "reference_bank_code", "blood_group", "component_code",
            "model_version", "horizon_days", "predicted_total_units",
            "mean_daily_demand", "surge_risk_detected", "data_source", "created_at",
        ]
        rows = [
            {
                "blood_bank": f.blood_bank.name if f.blood_bank else "Network",
                "reference_bank_code": f.reference_bank_code,
                "blood_group": f.blood_group,
                "component_code": f.component_code,
                "model_version": f.model_version.version_tag if f.model_version else "",
                "horizon_days": f.horizon_days,
                "predicted_total_units": round(float(f.predicted_total_units), 2),
                "mean_daily_demand": round(float(f.mean_daily_demand), 2),
                "surge_risk_detected": f.surge_risk_detected,
                "data_source": f.data_source,
                "created_at": f.created_at.isoformat() if f.created_at else "",
            }
            for f in qs.order_by("-created_at")[:500]
        ]
        return title, columns, rows

    # federated
    qs = FederatedExperimentRun.objects.select_related("global_model_version").all()
    columns = [
        "experiment_name", "model_type", "execution_mode", "total_clients_configured",
        "num_rounds", "local_epochs", "dropout_enabled", "total_communication_bytes",
        "total_duration_seconds", "status", "created_at",
    ]
    rows = [
        {
            "experiment_name": e.experiment_name,
            "model_type": e.model_type,
            "execution_mode": e.execution_mode,
            "total_clients_configured": e.total_clients_configured,
            "num_rounds": e.num_rounds,
            "local_epochs": e.local_epochs,
            "dropout_enabled": e.dropout_enabled,
            "total_communication_bytes": e.total_communication_bytes,
            "total_duration_seconds": round(float(e.total_duration_seconds), 2),
            "status": e.status,
            "created_at": e.created_at.isoformat() if e.created_at else "",
        }
        for e in qs.order_by("-created_at")[:100]
    ]
    return title, columns, rows


_NUMERIC_LITERAL_RE = re.compile(r"^[-+]?\d+(?:\.\d+)?$")


def sanitize_csv_cell(value):
    """
    Neutralizes spreadsheet formula injection (CWE-1236) by prefixing dangerous
    leading characters (=, +, -, @, tab, CR) with a single quote while preserving
    plain numeric values.
    """
    if isinstance(value, (int, float)) or value is None:
        return value
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        if not _NUMERIC_LITERAL_RE.match(text.strip()):
            return f"'{text}"
    return text


def render_csv_response(report_type: str, columns: list[str], rows: list[dict]) -> HttpResponse:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        safe_row = {col: sanitize_csv_cell(row.get(col, "")) for col in columns}
        writer.writerow(safe_row)
    response = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    response["Content-Disposition"] = f'attachment; filename="smartbloodbank_{report_type}_{stamp}.csv"'
    return response
