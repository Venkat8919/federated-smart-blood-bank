"""
Phase 10 — Federated Bank Cryptographic Identity & Key Management (Ed25519).

Strictly separates long-term bank authentication keys (Ed25519) from ephemeral
Bonawitz Secure Aggregation Diffie-Hellman keys (X25519 `sk_c`, `sk_s`).

Security guarantees:
- Private keys are stored ONLY as local PEM files under a protected runtime
  directory (chmod 0o600 on POSIX) — NEVER in PostgreSQL columns, API payloads, or logs.
- Public keys, SHA-256 fingerprints, expiration, and revocation status are exported
  to a public-only JSON registry consumed by the standalone Flower gRPC server.
"""

import base64
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
IDENTITIES_DIR = REPO_ROOT / "federated" / "runtime" / "identities"
PUBLIC_REGISTRY_PATH = IDENTITIES_DIR / "public_registry.json"


def compute_public_key_fingerprint(public_key_pem: str) -> str:
    return hashlib.sha256(public_key_pem.encode("utf-8")).hexdigest()


def generate_bank_ed25519_keypair(
    bank_id: str,
    validity_days: int = 365,
    output_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Generates an Ed25519 identity keypair for `bank_id`.
    Saves the private key ONLY on local disk (0o600 on POSIX) and returns
    public-only metadata safe for PostgreSQL storage and registry export.
    """
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()

    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    bank_dir = (output_dir or IDENTITIES_DIR) / str(bank_id)
    bank_dir.mkdir(parents=True, exist_ok=True)
    priv_path = bank_dir / "identity_ed25519_private.pem"
    pub_path = bank_dir / "identity_ed25519_public.pem"

    priv_path.write_bytes(priv_pem)
    try:
        os.chmod(priv_path, 0o600)
    except Exception:
        pass
    pub_path.write_text(pub_pem, encoding="utf-8")

    now = datetime.now(timezone.utc)
    return {
        "bank_id": str(bank_id),
        "algorithm": "Ed25519",
        "public_key_pem": pub_pem,
        "key_fingerprint": compute_public_key_fingerprint(pub_pem),
        "private_key_path": str(priv_path),
        "public_key_path": str(pub_path),
        "issued_at": now,
        "expires_at": now + timedelta(days=max(1, int(validity_days))),
    }


def load_private_key(path: str) -> Ed25519PrivateKey:
    raw = Path(path).read_bytes()
    key = serialization.load_pem_private_key(raw, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError(f"Expected Ed25519 private key at {path}.")
    return key


def load_public_key_pem(public_key_pem: str) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("Expected Ed25519 public key PEM.")
    return key


def sign_secagg_advertisement(
    private_key: Ed25519PrivateKey,
    bank_id: str,
    round_id: int,
    pk_c_b64: str,
    pk_s_b64: str,
) -> str:
    """Signs canonical SecAgg advertisement payload to bind ephemeral X25519 keys to bank identity."""
    msg = f"fsbb-secagg-id-v1|{int(round_id)}|{bank_id}|{pk_c_b64}|{pk_s_b64}".encode("utf-8")
    sig = private_key.sign(msg)
    return base64.b64encode(sig).decode("ascii")


def verify_secagg_advertisement(
    public_key_pem: str,
    bank_id: str,
    round_id: int,
    pk_c_b64: str,
    pk_s_b64: str,
    signature_b64: str,
) -> bool:
    """Verifies Ed25519 signature binding ephemeral X25519 (pk_c, pk_s) to `bank_id`."""
    try:
        pub = load_public_key_pem(public_key_pem)
        msg = f"fsbb-secagg-id-v1|{int(round_id)}|{bank_id}|{pk_c_b64}|{pk_s_b64}".encode("utf-8")
        pub.verify(base64.b64decode(signature_b64.encode("ascii")), msg)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def is_loopback_address(address: str) -> bool:
    host = str(address or "").strip().rsplit(":", 1)[0].strip("[]").lower()
    return host in ("127.0.0.1", "localhost", "::1", "0.0.0.0")


def export_public_registry(entries: Dict[str, Dict[str, Any]], path: Optional[Path] = None) -> Path:
    """Writes public-only authorized identity registry JSON (NEVER includes private keys)."""
    dest = path or PUBLIC_REGISTRY_PATH
    dest.parent.mkdir(parents=True, exist_ok=True)
    safe_entries = {}
    for bid, info in entries.items():
        safe_entries[str(bid)] = {
            "bank_id": str(bid),
            "public_key_pem": str(info["public_key_pem"]),
            "key_fingerprint": str(info.get("key_fingerprint") or ""),
            "credential_status": str(info.get("credential_status") or "ACTIVE"),
            "is_approved": bool(info.get("is_approved")),
            "is_active": bool(info.get("is_active")),
            "is_revoked": bool(info.get("is_revoked")),
            "expires_at": info.get("expires_at"),
            "allowed_experiments": list(info.get("allowed_experiments") or []),
        }
    dest.write_text(json.dumps({"banks": safe_entries}, indent=2), encoding="utf-8")
    return dest


def load_authorized_identity_pubkeys(
    registry_path: str,
    experiment_name: Optional[str] = None,
) -> Dict[str, str]:
    """
    Loads active, approved, non-revoked, non-expired Ed25519 public keys authorized
    for `experiment_name` from a public registry JSON.
    """
    data = json.loads(Path(registry_path).read_text(encoding="utf-8"))
    banks = data.get("banks") or {}
    now = datetime.now(timezone.utc)
    authorized: Dict[str, str] = {}
    for bid, info in banks.items():
        if not info.get("is_approved") or not info.get("is_active") or info.get("is_revoked"):
            continue
        if str(info.get("credential_status") or "").upper() != "ACTIVE":
            continue
        exp_raw = info.get("expires_at")
        if exp_raw:
            try:
                exp_dt = datetime.fromisoformat(str(exp_raw).replace("Z", "+00:00"))
                if exp_dt <= now:
                    continue
            except ValueError:
                continue
        allowed = info.get("allowed_experiments") or []
        if experiment_name and allowed and experiment_name not in allowed:
            continue
        pub_pem = info.get("public_key_pem")
        if pub_pem:
            authorized[str(bid)] = str(pub_pem)
    return authorized
