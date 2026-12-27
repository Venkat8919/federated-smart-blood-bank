"""
Phase 10 REST API Views — Federated Bank Identity & Network Management.

Private keys are NEVER stored in PostgreSQL and NEVER returned by any API endpoint.
"""

from datetime import datetime, timedelta, timezone

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.fl_views import _caller_reference_bank_code
from analytics.models import FederatedBankIdentity
from common.permissions import IsBankStaff, IsSystemAdmin, is_system_admin
from federated.security.identity import (
    export_public_registry,
    generate_bank_ed25519_keypair,
)


def _sync_public_registry() -> None:
    entries = {}
    for b in FederatedBankIdentity.objects.all():
        entries[b.federated_bank_id] = {
            "public_key_pem": b.public_key_pem,
            "key_fingerprint": b.key_fingerprint,
            "credential_status": b.credential_status,
            "is_approved": b.is_approved,
            "is_active": b.is_active,
            "is_revoked": b.is_revoked,
            "expires_at": b.expires_at.isoformat() if b.expires_at else None,
            "allowed_experiments": b.allowed_experiments or [],
        }
    export_public_registry(entries)


def _serialize_identity(obj: FederatedBankIdentity) -> dict:
    now = datetime.now(timezone.utc)
    is_expired = bool(obj.expires_at and obj.expires_at <= now)
    effective_status = (
        "REVOKED"
        if obj.is_revoked
        else ("EXPIRED" if is_expired else obj.credential_status)
    )
    return {
        "id": str(obj.id),
        "federated_bank_id": obj.federated_bank_id,
        "bank_name": obj.bank_name,
        "institution_info": obj.institution_info,
        "client_identity_cn": obj.client_identity_cn,
        "key_algorithm": obj.key_algorithm,
        "key_fingerprint": obj.key_fingerprint,
        "public_key_pem": obj.public_key_pem,
        "credential_status": effective_status,
        "is_approved": obj.is_approved,
        "is_active": obj.is_active,
        "is_revoked": obj.is_revoked,
        "revoked_reason": obj.revoked_reason,
        "allowed_experiments": obj.allowed_experiments or [],
        "registered_at": obj.registered_at.isoformat() if obj.registered_at else None,
        "expires_at": obj.expires_at.isoformat() if obj.expires_at else None,
        "last_rotated_at": obj.last_rotated_at.isoformat() if obj.last_rotated_at else None,
        "last_connected_at": obj.last_connected_at.isoformat() if obj.last_connected_at else None,
    }


class FederatedBankIdentityListView(APIView):
    permission_classes = [IsBankStaff]

    def get(self, request):
        qs = FederatedBankIdentity.objects.all().order_by("federated_bank_id")
        if not is_system_admin(request.user):
            bank_code = _caller_reference_bank_code(request.user)
            if bank_code:
                qs = qs.filter(federated_bank_id=bank_code)
            else:
                return Response({"banks": []})
        return Response({"banks": [_serialize_identity(b) for b in qs]})


class FederatedBankRegisterView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request):
        bank_id = str(request.data.get("federated_bank_id") or "").strip().upper()
        bank_name = str(request.data.get("bank_name") or "").strip()
        institution = str(request.data.get("institution_info") or "").strip()
        validity_days = max(1, min(int(request.data.get("validity_days") or 365), 1825))
        allowed_exps = request.data.get("allowed_experiments") or []

        if not bank_id or not bank_name:
            return Response(
                {"error": "Both 'federated_bank_id' and 'bank_name' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if FederatedBankIdentity.objects.filter(federated_bank_id=bank_id).exists():
            return Response(
                {"error": f"Bank ID '{bank_id}' is already registered."},
                status=status.HTTP_409_CONFLICT,
            )

        kp = generate_bank_ed25519_keypair(bank_id=bank_id, validity_days=validity_days)
        obj = FederatedBankIdentity.objects.create(
            federated_bank_id=bank_id,
            bank_name=bank_name,
            institution_info=institution,
            client_identity_cn=f"fl-client-{bank_id.lower()}",
            public_key_pem=kp["public_key_pem"],
            key_fingerprint=kp["key_fingerprint"],
            key_algorithm="Ed25519",
            credential_status="PENDING",
            is_approved=False,
            is_active=False,
            is_revoked=False,
            registered_at=kp["issued_at"],
            expires_at=kp["expires_at"],
            allowed_experiments=list(allowed_exps) if isinstance(allowed_exps, list) else [],
        )
        _sync_public_registry()
        payload = _serialize_identity(obj)
        payload["private_key_stored_at"] = kp["private_key_path"]
        return Response(payload, status=status.HTTP_201_CREATED)


class FederatedBankActionView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request, pk):
        try:
            obj = FederatedBankIdentity.objects.get(pk=pk)
        except FederatedBankIdentity.DoesNotExist:
            return Response({"error": "Federated bank identity not found."}, status=status.HTTP_404_NOT_FOUND)

        action = str(request.data.get("action") or "").strip().lower()
        now = datetime.now(timezone.utc)

        if action == "approve":
            if obj.is_revoked:
                return Response({"error": "Cannot approve a revoked bank identity."}, status=status.HTTP_400_BAD_REQUEST)
            obj.is_approved = True
            obj.is_active = True
            obj.credential_status = "ACTIVE"
        elif action == "activate":
            if obj.is_revoked:
                return Response({"error": "Cannot activate a revoked bank identity."}, status=status.HTTP_400_BAD_REQUEST)
            obj.is_active = True
            obj.credential_status = "ACTIVE"
        elif action == "suspend":
            obj.is_active = False
            obj.credential_status = "SUSPENDED"
        elif action == "revoke":
            obj.is_active = False
            obj.is_approved = False
            obj.is_revoked = True
            obj.credential_status = "REVOKED"
            obj.revoked_reason = str(request.data.get("reason") or "Revoked by System Administrator")[:250]
        elif action == "renew":
            if obj.is_revoked:
                return Response({"error": "Revoked identities must be re-registered, not renewed."}, status=status.HTTP_400_BAD_REQUEST)
            days = max(1, min(int(request.data.get("validity_days") or 365), 1825))
            obj.expires_at = now + timedelta(days=days)
            if obj.is_active:
                obj.credential_status = "ACTIVE"
        elif action == "rotate_key":
            if obj.is_revoked:
                return Response({"error": "Cannot rotate keys for a revoked identity."}, status=status.HTTP_400_BAD_REQUEST)
            days = max(1, min(int(request.data.get("validity_days") or 365), 1825))
            kp = generate_bank_ed25519_keypair(bank_id=obj.federated_bank_id, validity_days=days)
            obj.public_key_pem = kp["public_key_pem"]
            obj.key_fingerprint = kp["key_fingerprint"]
            obj.expires_at = kp["expires_at"]
            obj.last_rotated_at = now
        elif action == "set_experiments":
            allowed = request.data.get("allowed_experiments")
            obj.allowed_experiments = list(allowed) if isinstance(allowed, list) else []
        else:
            return Response(
                {"error": "Invalid action. Choose: approve, activate, suspend, revoke, renew, rotate_key, set_experiments."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        obj.save()
        _sync_public_registry()
        return Response(_serialize_identity(obj))
