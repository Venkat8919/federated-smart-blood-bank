"""
Bonawitz et al. (2017) Secure Aggregation Protocol for Flower Federated Learning.

Cryptographic primitives (all OpenSSL-backed via `cryptography` + Python `secrets`):
- Ephemeral X25519 Diffie-Hellman key agreement (separate keypairs per client per round:
  `c` for encrypted share transport, `s` for pairwise additive masking).
- HKDF-SHA256 key derivation with round/client/layer domain separation.
- AES-256-GCM authenticated encryption (random 96-bit nonce + bound AAD) for Shamir share
  envelopes so the server routes ciphertexts without being able to read any share.
- Shamir (t, n) threshold secret sharing over the Mersenne prime field F_{2^127 - 1}
  for both self-mask seeds (b_u) and pairwise DH secret keys (sk_u^s).
- OpenSSL ChaCha20 CSPRNG stream expansion for fixed-point additive masks modulo 2^64
  (scale Q = 2^24, precision ~6e-8; exact integer cancellation with zero float drift).

Protocol phases per round (executed over real Flower gRPC fit() RPCs):
  1. advertise : Clients publish fresh ephemeral public keys (pk_c, pk_s).
  2. share     : Clients Shamir-split (b_u, sk_u^s) and AES-256-GCM encrypt shares to peers.
  3. mask      : Clients train locally, encode (w_u * n_u) mod 2^64, add self-mask + pairwise
                 masks, and submit ONLY uniform-random-looking uint64 masked arrays.
  4. unmask    : Surviving clients reveal b_share ONLY for survivors (U3) and s_share ONLY
                 for dropouts (U2 \\ U3). Server reconstructs dropped pairwise masks & surviving
                 self-masks, cancels all masks mod 2^64, and recovers exact FedAvg aggregate.

Security boundary (honest-but-curious server):
- Individual client updates remain masked in Z_{2^64} throughout transit and aggregation.
- Server NEVER receives both b_share and s_share for the same client.
- Protocol aborts cleanly (QUORUM_NOT_MET) if active clients fall below threshold t.
- Full malicious-server PKI attestation and Byzantine gradient filtering (e.g. Krum) are
  outside honest-but-curious SecAgg and noted explicitly as remaining limitations.
"""

import base64
import hashlib
import json
import math
import os
import secrets
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

PROTOCOL_NAME = "BONAWITZ_2017_X25519_AES256GCM_SHAMIR_Z2P64"
SHAMIR_PRIME = (1 << 127) - 1  # Mersenne prime M127
FIXED_POINT_SCALE = 1 << 24  # 16,777,216 ticks per unit (~6e-8 precision)
MAX_ABS_WEIGHT = 1e4  # Bounds check preventing int64 overflow during fixed-point encode
_CHUNK_BYTES = 11  # 3 chunks * 11 bytes = 33 bytes >= 32-byte key; 88 bits < 127 bits
_SECRET_LEN = 32
_CHACHA_NONCE = b"\x00" * 16  # Unique key per (round, pair, layer) derived via HKDF-SHA256


# =============================================================================
# 1. Shamir (t, n) Threshold Secret Sharing over F_{2^127 - 1}
# =============================================================================

def _split_secret_to_ints(secret_bytes: bytes) -> List[int]:
    if len(secret_bytes) != _SECRET_LEN:
        raise ValueError(f"Secret must be {_SECRET_LEN} bytes (got {len(secret_bytes)}).")
    padded = secret_bytes + b"\x00"  # 33 bytes -> 3 exact 11-byte chunks
    return [
        int.from_bytes(padded[i : i + _CHUNK_BYTES], "big")
        for i in range(0, len(padded), _CHUNK_BYTES)
    ]


def _ints_to_secret(chunks: List[int]) -> bytes:
    if len(chunks) != 3:
        raise ValueError("Expected 3 field chunks to reconstruct 32-byte secret.")
    raw = b"".join(int(c % SHAMIR_PRIME).to_bytes(_CHUNK_BYTES, "big") for c in chunks)
    return raw[:_SECRET_LEN]


def shamir_split(secret_bytes: bytes, threshold: int, num_shares: int) -> List[Tuple[int, List[int]]]:
    """Splits a 32-byte secret into `num_shares` shares with reconstruction threshold `t`."""
    if threshold < 2:
        raise ValueError(f"Shamir threshold must be >= 2 (got {threshold}).")
    if num_shares < threshold:
        raise ValueError(f"num_shares ({num_shares}) must be >= threshold ({threshold}).")
    chunks = _split_secret_to_ints(secret_bytes)
    # Build random polynomial of degree (threshold - 1) per chunk
    polys = [
        [c] + [secrets.randbelow(SHAMIR_PRIME) for _ in range(threshold - 1)]
        for c in chunks
    ]
    shares: List[Tuple[int, List[int]]] = []
    for x in range(1, num_shares + 1):
        ys = []
        for coeffs in polys:
            val = 0
            x_pow = 1
            for coeff in coeffs:
                val = (val + coeff * x_pow) % SHAMIR_PRIME
                x_pow = (x_pow * x) % SHAMIR_PRIME
            ys.append(val)
        shares.append((x, ys))
    return shares


def shamir_reconstruct(shares: List[Tuple[int, List[int]]], threshold: int) -> bytes:
    """Reconstructs a 32-byte secret from >= `threshold` shares via Lagrange interpolation at x=0."""
    if len(shares) < threshold:
        raise ValueError(f"Insufficient shares: got {len(shares)}, need >= {threshold}.")
    selected = shares[:threshold]
    xs = [int(x) for x, _ in selected]
    if len(set(xs)) != len(xs) or any(x <= 0 or x >= SHAMIR_PRIME for x in xs):
        raise ValueError("Invalid or duplicate Shamir share x-coordinates.")

    chunks: List[int] = []
    for chunk_idx in range(3):
        secret_val = 0
        for i in range(threshold):
            xi = xs[i]
            yi = int(selected[i][1][chunk_idx]) % SHAMIR_PRIME
            num = 1
            den = 1
            for j in range(threshold):
                if i == j:
                    continue
                xj = xs[j]
                num = (num * (-xj)) % SHAMIR_PRIME
                den = (den * (xi - xj)) % SHAMIR_PRIME
            lagrange = (num * pow(den, -1, SHAMIR_PRIME)) % SHAMIR_PRIME
            secret_val = (secret_val + yi * lagrange) % SHAMIR_PRIME
        chunks.append(secret_val)
    return _ints_to_secret(chunks)


# =============================================================================
# 2. X25519 ECDH, HKDF-SHA256, AES-256-GCM & ChaCha20 Mask Expansion
# =============================================================================

def _b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def _hkdf_key(ikm: bytes, salt: bytes, info: bytes, length: int = 32) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=length,
        salt=salt,
        info=info,
    ).derive(ikm)


def _pub_bytes(priv: X25519PrivateKey) -> bytes:
    return priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def _load_pub(raw: bytes) -> X25519PublicKey:
    if len(raw) != 32:
        raise ValueError(f"Invalid X25519 public key length: {len(raw)}.")
    return X25519PublicKey.from_public_bytes(raw)


def _pair_mask_seed(shared_secret: bytes, round_id: int, cid_a: str, cid_b: str) -> bytes:
    ordered = sorted([cid_a, cid_b])
    salt = f"fsbb-secagg-pair-v1:r{round_id}".encode("utf-8")
    info = f"{ordered[0]}|{ordered[1]}".encode("utf-8")
    return _hkdf_key(shared_secret, salt=salt, info=info, length=32)


def _envelope_key(shared_secret: bytes, round_id: int, sender_id: str, recipient_id: str) -> bytes:
    salt = f"fsbb-secagg-env-v1:r{round_id}".encode("utf-8")
    info = f"{sender_id}->{recipient_id}".encode("utf-8")
    return _hkdf_key(shared_secret, salt=salt, info=info, length=32)


def expand_mask_uint64(seed_32: bytes, round_id: int, layer_idx: int, shape: Tuple[int, ...], tag: str = "mask") -> np.ndarray:
    """
    Expands a 32-byte cryptographic seed into a uint64 mask tensor of exact `shape`
    using HKDF-SHA256 + OpenSSL ChaCha20.
    """
    count = int(np.prod(shape))
    nbytes = count * 8
    layer_key = _hkdf_key(
        seed_32,
        salt=f"fsbb-secagg-{tag}:r{round_id}".encode("utf-8"),
        info=f"layer:{layer_idx}:shape:{shape}".encode("utf-8"),
        length=32,
    )
    encryptor = Cipher(algorithms.ChaCha20(layer_key, _CHACHA_NONCE), mode=None).encryptor()
    stream = encryptor.update(b"\x00" * nbytes) + encryptor.finalize()
    return np.frombuffer(stream, dtype=np.uint64).reshape(shape).copy()


def quantize_weighted_tensor(arr: np.ndarray, weight: int) -> np.ndarray:
    """Encodes float tensor * sample_count into uint64 fixed-point representation mod 2^64."""
    arr_f = np.asarray(arr, dtype=np.float64)
    if not np.all(np.isfinite(arr_f)):
        raise ValueError("Cannot mask tensor containing NaN/Inf values.")
    max_abs = float(np.max(np.abs(arr_f))) if arr_f.size else 0.0
    if max_abs > MAX_ABS_WEIGHT:
        raise ValueError(f"Weight magnitude {max_abs:.2f} exceeds safe fixed-point bound {MAX_ABS_WEIGHT}.")
    scaled = np.rint(arr_f * float(weight) * float(FIXED_POINT_SCALE))
    if np.any(np.abs(scaled) >= (1 << 62)):
        raise ValueError("Fixed-point encoding overflow guard triggered.")
    return scaled.astype(np.int64).view(np.uint64)


def dequantize_aggregate_tensor(sum_uint64: np.ndarray, total_examples: int) -> np.ndarray:
    """Decodes unmasked summed uint64 fixed-point tensor back to float32 FedAvg average."""
    if total_examples <= 0:
        raise ValueError("Total examples must be > 0 for dequantization.")
    signed = np.asarray(sum_uint64, dtype=np.uint64).view(np.int64).astype(np.float64)
    return (signed / (float(FIXED_POINT_SCALE) * float(total_examples))).astype(np.float32)


def _tensor_list_sha256(tensors: List[np.ndarray]) -> str:
    h = hashlib.sha256()
    for t in tensors:
        h.update(str(t.dtype).encode("ascii"))
        h.update(str(t.shape).encode("ascii"))
        h.update(np.ascontiguousarray(t).tobytes())
    return h.hexdigest()


# =============================================================================
# 3. Client-Side Stateful Bonawitz Session
# =============================================================================

class SecAggClientSession:
    """
    Holds ephemeral cryptographic state for a SINGLE blood-bank client in a SINGLE round.
    Secret keys (`_sk_c`, `_sk_s`, `_b_u`) and decrypted peer shares NEVER leave the client
    except via protocol-mandated selective disclosure in Phase 4 (`unmask`).
    """

    def __init__(
        self,
        client_id: str,
        round_id: int,
        threshold: int,
        identity_private_key: Any = None,
    ):
        self.client_id = str(client_id)
        self.round_id = int(round_id)
        self.threshold = int(threshold)
        self._identity_private_key = identity_private_key
        self._sk_c = X25519PrivateKey.generate()
        self._sk_s = X25519PrivateKey.generate()
        self._b_u = secrets.token_bytes(_SECRET_LEN)
        self._u1_index: Dict[str, int] = {}
        self._u1_pubs: Dict[str, Tuple[X25519PublicKey, X25519PublicKey]] = {}
        self._peer_shares: Dict[str, Dict[str, Any]] = {}
        self._u2_ids: List[str] = []

    def advertise(self) -> Dict[str, str]:
        """Phase 1: return fresh ephemeral public keys (signed with Ed25519 identity key if configured)."""
        pk_c_b64 = _b64e(_pub_bytes(self._sk_c))
        pk_s_b64 = _b64e(_pub_bytes(self._sk_s))
        ad = {
            "client_id": self.client_id,
            "secagg_round_id": str(self.round_id),
            "pk_c": pk_c_b64,
            "pk_s": pk_s_b64,
        }
        if self._identity_private_key is not None:
            from federated.security.identity import sign_secagg_advertisement
            ad["id_sig"] = sign_secagg_advertisement(
                self._identity_private_key, self.client_id, self.round_id, pk_c_b64, pk_s_b64
            )
        return ad

    def share(self, directory: Dict[str, Dict[str, str]]) -> Dict[str, str]:
        """
        Phase 2: Shamir-split (b_u, sk_s) across U1 and AES-256-GCM encrypt each peer's
        shares using X25519 ECDH key agreement. Server receives ONLY ciphertexts.
        """
        u1_ids = sorted(directory.keys())
        if self.client_id not in u1_ids:
            raise ValueError(f"Client '{self.client_id}' missing from U1 directory.")
        if len(u1_ids) < self.threshold:
            raise ValueError(f"U1 size {len(u1_ids)} < threshold {self.threshold}.")

        self._u1_index = {cid: idx + 1 for idx, cid in enumerate(u1_ids)}
        self._u1_pubs = {
            cid: (_load_pub(_b64d(info["pk_c"])), _load_pub(_b64d(info["pk_s"])))
            for cid, info in directory.items()
        }

        b_shares = shamir_split(self._b_u, self.threshold, len(u1_ids))
        sk_s_raw = self._sk_s.private_bytes_raw()
        s_shares = shamir_split(sk_s_raw, self.threshold, len(u1_ids))

        envelopes: Dict[str, Dict[str, str]] = {}
        for idx, peer_id in enumerate(u1_ids):
            x_coord, b_ys = b_shares[idx]
            _, s_ys = s_shares[idx]
            payload = {
                "x": x_coord,
                "b": [str(v) for v in b_ys],
                "s": [str(v) for v in s_ys],
            }
            if peer_id == self.client_id:
                # Retain own share locally without sending over network
                self._peer_shares[self.client_id] = payload
                continue

            peer_pk_c, _ = self._u1_pubs[peer_id]
            shared = self._sk_c.exchange(peer_pk_c)
            enc_key = _envelope_key(shared, self.round_id, self.client_id, peer_id)
            nonce = os.urandom(12)
            aad = f"{self.round_id}|{self.client_id}|{peer_id}".encode("utf-8")
            ct = AESGCM(enc_key).encrypt(nonce, json.dumps(payload).encode("utf-8"), aad)
            envelopes[peer_id] = {"n": _b64e(nonce), "c": _b64e(ct)}

        return envelopes

    def receive_and_mask(
        self,
        local_weights: List[np.ndarray],
        num_examples: int,
        u2_ids: List[str],
        inbox: Dict[str, Dict[str, str]],
    ) -> Tuple[List[np.ndarray], str]:
        """
        Phase 3: decrypt peer share envelopes (failing closed on InvalidTag),
        encode weighted local update mod 2^64, add self-mask + pairwise masks.
        """
        if num_examples <= 0:
            raise ValueError(f"num_examples must be > 0 (got {num_examples}).")
        self._u2_ids = sorted(u2_ids)
        if len(self._u2_ids) < self.threshold:
            raise ValueError(f"U2 size {len(self._u2_ids)} < threshold {self.threshold}.")

        # Decrypt & authenticate every incoming peer share envelope
        for sender_id, env in inbox.items():
            if sender_id not in self._u1_pubs or sender_id == self.client_id:
                continue
            sender_pk_c, _ = self._u1_pubs[sender_id]
            shared = self._sk_c.exchange(sender_pk_c)
            enc_key = _envelope_key(shared, self.round_id, sender_id, self.client_id)
            nonce = _b64d(env["n"])
            ct = _b64d(env["c"])
            aad = f"{self.round_id}|{sender_id}|{self.client_id}".encode("utf-8")
            try:
                pt = AESGCM(enc_key).decrypt(nonce, ct, aad)
            except InvalidTag as exc:
                raise ValueError(
                    f"AES-256-GCM authentication failed for share from '{sender_id}'."
                ) from exc
            parsed = json.loads(pt.decode("utf-8"))
            if int(parsed["x"]) != self._u1_index[self.client_id]:
                raise ValueError(f"Share coordinate mismatch from '{sender_id}'.")
            self._peer_shares[sender_id] = parsed

        # Quantize weighted local update mod 2^64
        masked_layers: List[np.ndarray] = [
            quantize_weighted_tensor(arr, num_examples) for arr in local_weights
        ]

        # Add self-mask p_u mod 2^64
        for l_idx, layer in enumerate(masked_layers):
            self_mask = expand_mask_uint64(self._b_u, self.round_id, l_idx, layer.shape, tag="self")
            masked_layers[l_idx] = layer + self_mask  # uint64 wraps cleanly mod 2^64

        # Add pairwise ECDH masks +/- p_{u,v} mod 2^64 across U2 \ {u}
        for peer_id in self._u2_ids:
            if peer_id == self.client_id:
                continue
            _, peer_pk_s = self._u1_pubs[peer_id]
            dh_shared = self._sk_s.exchange(peer_pk_s)
            pair_seed = _pair_mask_seed(dh_shared, self.round_id, self.client_id, peer_id)
            sign_add = self.client_id < peer_id
            for l_idx, layer in enumerate(masked_layers):
                pm = expand_mask_uint64(pair_seed, self.round_id, l_idx, layer.shape, tag="pair")
                if sign_add:
                    masked_layers[l_idx] = masked_layers[l_idx] + pm
                else:
                    masked_layers[l_idx] = masked_layers[l_idx] - pm

        payload_sha = _tensor_list_sha256(masked_layers)
        return masked_layers, payload_sha

    def unmask(self, u3_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        Phase 4: Selective Bonawitz share disclosure.
        - For surviving clients v in U3: release ONLY b_share (self-mask seed).
        - For dropped clients d in U2 \\ U3: release ONLY s_share (pairwise secret key).
        Never releases both b_share and s_share for the same client.
        """
        u3_set = set(u3_ids)
        dropped_set = set(self._u2_ids) - u3_set
        b_out: Dict[str, Dict[str, Any]] = {}
        s_out: Dict[str, Dict[str, Any]] = {}

        for cid in sorted(u3_set):
            if cid in self._peer_shares:
                sh = self._peer_shares[cid]
                b_out[cid] = {"x": sh["x"], "y": sh["b"]}
        for cid in sorted(dropped_set):
            if cid in self._peer_shares:
                sh = self._peer_shares[cid]
                s_out[cid] = {"x": sh["x"], "y": sh["s"]}
        self.clear_secrets()
        return {"b_shares": b_out, "s_shares": s_out}

    def clear_secrets(self) -> None:
        """Clears ephemeral secret keys, mask seed, and decrypted peer shares from memory."""
        self._sk_c = None
        self._sk_s = None
        self._b_u = b""
        self._peer_shares.clear()
        self._u1_pubs.clear()
        self._u1_index.clear()
        self._u2_ids.clear()


# =============================================================================
# 4. Server-Side Coordinator (Never Sees Any Individual Unmasked Update)
# =============================================================================

class SecAggServerRound:
    """Coordinates one round of Bonawitz Secure Aggregation on the Flower server."""

    def __init__(
        self,
        round_id: int,
        threshold: int,
        reference_shapes: Optional[List[Tuple[int, ...]]] = None,
        identity_pubkeys: Optional[Dict[str, str]] = None,
    ):
        self.round_id = int(round_id)
        self.threshold = int(threshold)
        self.reference_shapes = reference_shapes
        self.identity_pubkeys = identity_pubkeys
        self.u1_directory: Dict[str, Dict[str, str]] = {}
        self.u2_ids: List[str] = []
        self.inboxes: Dict[str, Dict[str, Dict[str, str]]] = {}
        self.masked_submissions: Dict[str, List[np.ndarray]] = {}
        self.client_weights: Dict[str, int] = {}
        self.client_losses: Dict[str, float] = {}
        self.rejected_updates: List[str] = []
        self.dropped_clients: List[str] = []

    def record_advertisements(self, ads: Dict[str, Dict[str, str]]) -> Dict[str, Dict[str, str]]:
        merged: Dict[str, Dict[str, str]] = dict(self.u1_directory)
        round_rejections: List[str] = []
        for cid, info in ads.items():
            cid_str = str(cid)
            if not isinstance(info, dict):
                round_rejections.append(f"{cid_str}: malformed advertisement payload")
                continue
            if cid_str in merged:
                round_rejections.append(f"{cid_str}: duplicate advertisement rejected")
                continue
            raw_round = info.get("secagg_round_id")
            if raw_round is None or isinstance(raw_round, bool):
                round_rejections.append(f"{cid_str}: missing or invalid secagg_round_id")
                continue
            try:
                ad_round = int(raw_round)
            except (TypeError, ValueError):
                round_rejections.append(f"{cid_str}: non-integer secagg_round_id={raw_round!r}")
                continue
            if ad_round != self.round_id:
                round_rejections.append(
                    f"{cid_str}: secagg_round_id mismatch (got {ad_round}, expected {self.round_id})"
                )
                continue
            if self.identity_pubkeys is not None:
                from federated.security.identity import verify_secagg_advertisement
                pub_pem = self.identity_pubkeys.get(cid_str)
                sig_b64 = info.get("id_sig")
                if not pub_pem:
                    round_rejections.append(f"{cid_str}: unauthorized or revoked bank identity")
                    continue
                if not sig_b64 or not verify_secagg_advertisement(
                    pub_pem, cid_str, self.round_id, str(info.get("pk_c", "")), str(info.get("pk_s", "")), str(sig_b64)
                ):
                    round_rejections.append(f"{cid_str}: invalid Ed25519 identity signature on advertisement")
                    continue
            try:
                _load_pub(_b64d(info["pk_c"]))
                _load_pub(_b64d(info["pk_s"]))
                merged[cid_str] = {"pk_c": info["pk_c"], "pk_s": info["pk_s"]}
            except Exception as exc:
                round_rejections.append(f"{cid_str}: invalid public key ({exc})")
        if len(merged) < self.threshold:
            raise ValueError(
                f"QUORUM_NOT_MET in advertise: {len(merged)} < {self.threshold}."
            )
        self.rejected_updates.extend(round_rejections)
        self.u1_directory = merged
        return dict(self.u1_directory)

    def record_share_envelopes(self, envelopes_by_sender: Dict[str, Dict[str, Dict[str, str]]]) -> List[str]:
        valid_senders: List[str] = []
        self.inboxes = {cid: {} for cid in self.u1_directory}
        for sender_id, per_peer in envelopes_by_sender.items():
            if sender_id not in self.u1_directory or not isinstance(per_peer, dict):
                continue
            valid_senders.append(sender_id)
            for recipient_id, env in per_peer.items():
                if recipient_id in self.inboxes and isinstance(env, dict) and "n" in env and "c" in env:
                    self.inboxes[recipient_id][sender_id] = env
        if len(valid_senders) < self.threshold:
            raise ValueError(f"QUORUM_NOT_MET in share: {len(valid_senders)} < {self.threshold}.")
        self.u2_ids = sorted(valid_senders)
        return self.u2_ids

    def validate_and_record_masked(
        self,
        client_id: str,
        masked_tensors: List[np.ndarray],
        num_examples: int,
        train_loss: float,
        declared_sha256: Optional[str] = None,
    ) -> Tuple[bool, str]:
        if client_id not in self.u2_ids:
            msg = f"{client_id}: not authorized in U2"
            self.rejected_updates.append(msg)
            return False, msg
        if client_id in self.masked_submissions:
            msg = f"{client_id}: duplicate masked submission rejected"
            self.rejected_updates.append(msg)
            return False, msg
        if num_examples is None or num_examples <= 0:
            msg = f"{client_id}: invalid num_examples={num_examples}"
            self.rejected_updates.append(msg)
            return False, msg
        try:
            loss_f = float(train_loss)
            if not math.isfinite(loss_f) or loss_f < 0:
                msg = f"{client_id}: invalid train_loss={train_loss}"
                self.rejected_updates.append(msg)
                return False, msg
        except (TypeError, ValueError):
            msg = f"{client_id}: non-numeric train_loss={train_loss}"
            self.rejected_updates.append(msg)
            return False, msg

        if not masked_tensors:
            msg = f"{client_id}: empty masked payload"
            self.rejected_updates.append(msg)
            return False, msg
        if self.reference_shapes is not None:
            if len(masked_tensors) != len(self.reference_shapes):
                msg = f"{client_id}: tensor count mismatch"
                self.rejected_updates.append(msg)
                return False, msg
            for idx, (arr, exp_shape) in enumerate(zip(masked_tensors, self.reference_shapes)):
                if arr.shape != exp_shape:
                    msg = f"{client_id}: tensor {idx} shape mismatch ({arr.shape} != {exp_shape})"
                    self.rejected_updates.append(msg)
                    return False, msg
        for idx, arr in enumerate(masked_tensors):
            if arr.dtype != np.uint64:
                msg = f"{client_id}: tensor {idx} must be uint64 (got {arr.dtype})"
                self.rejected_updates.append(msg)
                return False, msg
        if declared_sha256 and _tensor_list_sha256(masked_tensors) != declared_sha256:
            msg = f"{client_id}: masked payload SHA-256 mismatch"
            self.rejected_updates.append(msg)
            return False, msg

        if self.reference_shapes is None:
            self.reference_shapes = [a.shape for a in masked_tensors]
        self.masked_submissions[client_id] = [a.copy() for a in masked_tensors]
        self.client_weights[client_id] = int(num_examples)
        self.client_losses[client_id] = loss_f
        return True, "ok"

    def finalize_u3(self) -> Tuple[List[str], List[str]]:
        u3 = sorted(self.masked_submissions.keys())
        self.dropped_clients = sorted(set(self.u2_ids) - set(u3))
        if len(u3) < self.threshold:
            raise ValueError(f"QUORUM_NOT_MET in mask: {len(u3)} < {self.threshold}.")
        return u3, self.dropped_clients

    def aggregate_with_unmask_shares(
        self,
        unmask_by_client: Dict[str, Dict[str, Dict[str, Any]]],
    ) -> Tuple[List[np.ndarray], Dict[str, Any]]:
        """
        Reconstructs self-masks for U3 survivors and pairwise masks ONLY for U2 \\ U3
        dropouts, cancels all masks exactly in Z_{2^64}, and returns the exact FedAvg model.
        """
        u3 = sorted(self.masked_submissions.keys())
        u4 = sorted(cid for cid in unmask_by_client if cid in u3)
        if len(u4) < self.threshold:
            raise ValueError(f"QUORUM_NOT_MET in unmask: {len(u4)} < {self.threshold}.")

        dropped = sorted(set(self.u2_ids) - set(u3))

        # Reconstruct self-mask seed b_v for every surviving client v in U3
        b_seeds: Dict[str, bytes] = {}
        for target_id in u3:
            shares = []
            for reporter_id in u4:
                entry = unmask_by_client[reporter_id].get("b_shares", {}).get(target_id)
                if entry is not None:
                    shares.append((int(entry["x"]), [int(v) for v in entry["y"]]))
            b_seeds[target_id] = shamir_reconstruct(shares, self.threshold)

        # Reconstruct sk_d^s ONLY for dropped clients d in U2 \ U3
        dropped_sks: Dict[str, X25519PrivateKey] = {}
        for drop_id in dropped:
            shares = []
            for reporter_id in u4:
                entry = unmask_by_client[reporter_id].get("s_shares", {}).get(drop_id)
                if entry is not None:
                    shares.append((int(entry["x"]), [int(v) for v in entry["y"]]))
            sk_raw = shamir_reconstruct(shares, self.threshold)
            dropped_sks[drop_id] = X25519PrivateKey.from_private_bytes(sk_raw)

        # Sum masked payloads mod 2^64 across U3
        num_layers = len(self.masked_submissions[u3[0]])
        agg_sum = [
            np.zeros_like(self.masked_submissions[u3[0]][l_idx], dtype=np.uint64)
            for l_idx in range(num_layers)
        ]
        for cid in u3:
            for l_idx in range(num_layers):
                agg_sum[l_idx] = agg_sum[l_idx] + self.masked_submissions[cid][l_idx]

        # Subtract surviving self-masks p_v mod 2^64
        for cid in u3:
            seed = b_seeds[cid]
            for l_idx in range(num_layers):
                sm = expand_mask_uint64(seed, self.round_id, l_idx, agg_sum[l_idx].shape, tag="self")
                agg_sum[l_idx] = agg_sum[l_idx] - sm

        # Cancel dropped clients' pairwise masks against surviving U3 clients ONLY
        # Survivor v added +p_{v,d} if v < d else -p_{v,d}; to cancel we subtract +p_{v,d} (add -p_{v,d})
        # or add +p_{v,d} if d < v.
        for drop_id in dropped:
            drop_sk = dropped_sks[drop_id]
            for surv_id in u3:
                _, surv_pk_s = (
                    _load_pub(_b64d(self.u1_directory[surv_id]["pk_c"])),
                    _load_pub(_b64d(self.u1_directory[surv_id]["pk_s"])),
                )
                dh_shared = drop_sk.exchange(surv_pk_s)
                pair_seed = _pair_mask_seed(dh_shared, self.round_id, drop_id, surv_id)
                surv_added_plus = surv_id < drop_id
                for l_idx in range(num_layers):
                    pm = expand_mask_uint64(pair_seed, self.round_id, l_idx, agg_sum[l_idx].shape, tag="pair")
                    if surv_added_plus:
                        agg_sum[l_idx] = agg_sum[l_idx] - pm
                    else:
                        agg_sum[l_idx] = agg_sum[l_idx] + pm

        total_examples = sum(self.client_weights[cid] for cid in u3)
        agg_float = [dequantize_aggregate_tensor(layer, total_examples) for layer in agg_sum]
        if any(not np.all(np.isfinite(a)) for a in agg_float):
            raise ValueError("Non-finite values detected in unmasked aggregate.")

        weighted_loss = sum(self.client_weights[c] * self.client_losses[c] for c in u3) / float(total_examples)
        summary = {
            "protocol": PROTOCOL_NAME,
            "round_id": self.round_id,
            "threshold": self.threshold,
            "u1_advertised": len(self.u1_directory),
            "u2_shared": len(self.u2_ids),
            "u3_masked": len(u3),
            "u4_unmasked": len(u4),
            "participating_clients": u3,
            "dropped_clients": dropped,
            "rejected_updates": len(self.rejected_updates),
            "total_examples": int(total_examples),
            "weighted_train_loss": round(float(weighted_loss), 5),
            "status": "AGGREGATED",
        }
        return agg_float, summary

    def clear_ephemeral_state(self) -> None:
        """Clears masked payloads, encrypted share inboxes, and round directory after aggregation."""
        self.masked_submissions.clear()
        self.inboxes.clear()
        self.u1_directory.clear()


# =============================================================================
# 5. Compatibility Helpers (Backed by Real X25519 + ChaCha20 + Z_{2^64})
# =============================================================================

_COMPAT_STATE: Dict[Tuple[int, Tuple[str, ...]], Tuple[SecAggServerRound, Dict[str, SecAggClientSession], Dict[str, int]]] = {}


def mask_client_updates(
    client_updates: Dict[str, List[np.ndarray]],
    client_weights: Dict[str, int],
    round_id: int = 1,
    pair_secrets: Optional[Dict[Tuple[str, str], bytes]] = None,
    mask_scale: float = 0.5,
) -> Dict[str, List[np.ndarray]]:
    """
    Backwards-compatible full-participation wrapper running real X25519 + AES-256-GCM +
    Shamir + Z_{2^64} ChaCha20 masking across all supplied clients (no hardcoded secrets).
    """
    _ = (pair_secrets, mask_scale)
    cids = sorted(client_updates.keys())
    if len(cids) < 2:
        raise ValueError("Secure aggregation requires at least 2 participating clients.")
    threshold = max(2, len(cids))
    sessions = {cid: SecAggClientSession(cid, round_id, threshold) for cid in cids}
    srv = SecAggServerRound(round_id=round_id, threshold=threshold)
    directory = srv.record_advertisements({cid: s.advertise() for cid, s in sessions.items()})
    envelopes = {cid: s.share(directory) for cid, s in sessions.items()}
    u2 = srv.record_share_envelopes(envelopes)

    masked_out: Dict[str, List[np.ndarray]] = {}
    for cid in cids:
        masked, sha = sessions[cid].receive_and_mask(
            client_updates[cid], int(client_weights[cid]), u2, srv.inboxes[cid]
        )
        ok, msg = srv.validate_and_record_masked(cid, masked, int(client_weights[cid]), 0.0, sha)
        if not ok:
            raise ValueError(msg)
        masked_out[cid] = masked
    _COMPAT_STATE[(round_id, tuple(cids))] = (srv, sessions, {c: int(client_weights[c]) for c in cids})
    return masked_out


def aggregate_masked_updates(
    masked_updates: Dict[str, List[np.ndarray]],
    client_weights: Dict[str, int],
    round_id: int = 1,
) -> List[np.ndarray]:
    """
    Backwards-compatible unmask/aggregate wrapper completing Shamir mask cancellation
    for the session created by `mask_client_updates()`.
    """
    _ = client_weights
    cids = tuple(sorted(masked_updates.keys()))
    key = (round_id, cids)
    if key not in _COMPAT_STATE:
        # Match by client set if caller omitted round_id
        matches = [k for k in _COMPAT_STATE if k[1] == cids]
        if not matches:
            raise ValueError("No active SecAgg session found for supplied masked updates.")
        key = matches[-1]
    srv, sessions, _ = _COMPAT_STATE.pop(key)
    u3, _ = srv.finalize_u3()
    unmask = {cid: sessions[cid].unmask(u3) for cid in u3}
    agg, _ = srv.aggregate_with_unmask_shares(unmask)
    return agg
