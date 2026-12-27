"""
CLI runner for individual Federated Blood Bank Flower clients.

Enables distributed node startup from individual terminal instances or hospital edge servers:
    python federated/clients/client_runner.py --bank-id BB-METRO-01 --server 127.0.0.1:8080
"""

import os
import sys
import argparse

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import flwr as fl
from federated.clients.blood_bank_client import create_client


def run_client(
    client_id: str,
    server_address: str = "127.0.0.1:8080",
    model_type: str = "lstm",
    root_cert_path: str = None,
    local_epochs: int = 2,
    lr: float = 1e-3,
    batch_size: int = 128,
    seed: int = None,
    data_dir: str = None,
    max_batches: int = None,
    secure_agg: bool = False,
    proximal_mu: float = 0.0,
    rare_group_weight: float = 1.0,
    identity_key_path: str = None,
):
    from federated.security.identity import is_loopback_address
    if not is_loopback_address(server_address) and not root_cert_path:
        raise RuntimeError(
            f"Refusing plaintext gRPC connection to non-loopback server '{server_address}'. "
            "Supply --tls-ca / FL_TLS_CA_CERT for remote multi-bank connections."
        )
    print(
        f"Starting Flower Client '{client_id}' (pid={os.getpid()}, model={model_type}, "
        f"local_epochs={local_epochs}, lr={lr}, seed={seed}, secure_agg={secure_agg}, "
        f"proximal_mu={proximal_mu}, rare_weight={rare_group_weight}, "
        f"identity_auth={bool(identity_key_path)}) connecting to {server_address}..."
    )
    client = create_client(
        client_id=client_id,
        model_type=model_type,
        base_dir=data_dir,
        batch_size=batch_size,
        local_epochs=local_epochs,
        lr=lr,
        seed=seed,
        max_batches=max_batches,
        secure_agg=secure_agg,
        proximal_mu=proximal_mu,
        rare_group_weight=rare_group_weight,
        identity_key_path=identity_key_path,
    )

    root_certificates = None
    if root_cert_path:
        if not os.path.exists(root_cert_path):
            raise FileNotFoundError(f"TLS root CA certificate not found: {root_cert_path}")
        with open(root_cert_path, "rb") as f:
            root_certificates = f.read()
        print(f"  [TLS] Using root CA certificate: {root_cert_path}")

    fl.client.start_client(
        server_address=server_address,
        client=client.to_client(),
        root_certificates=root_certificates,
        insecure=root_certificates is None,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start Federated Blood Bank Client")
    parser.add_argument("--bank-id", type=str, required=True, choices=["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"], help="Blood bank node ID")
    parser.add_argument("--server", type=str, default="127.0.0.1:8080", help="Flower server gRPC address")
    parser.add_argument("--model", type=str, default="lstm", choices=["lstm", "gru"], help="Model architecture")
    parser.add_argument("--local-epochs", type=int, default=2, help="Default local epochs per round")
    parser.add_argument("--lr", type=float, default=1e-3, help="Default client learning rate")
    parser.add_argument("--batch-size", type=int, default=128, help="Local DataLoader batch size")
    parser.add_argument("--seed", type=int, default=None, help="Reproducibility seed")
    parser.add_argument("--data-dir", type=str, default=None, help="Override isolated client data base dir")
    parser.add_argument("--max-batches", type=int, default=None, help="Optional cap on batches per epoch/eval")
    parser.add_argument("--secure-agg", action="store_true", help="Enable Bonawitz (2017) Secure Aggregation (X25519 + AES-256-GCM + Shamir)")
    parser.add_argument("--proximal-mu", type=float, default=0.0, help="FedProx proximal regularization coefficient (0 = standard FedAvg)")
    parser.add_argument("--rare-group-weight", type=float, default=1.0, help="Loss weight boost for rare Rh-negative groups (A-, B-, AB-, O-)")
    parser.add_argument("--identity-key", type=str, default=os.getenv("FL_IDENTITY_PRIVATE_KEY"), help="Path to bank Ed25519 private key PEM")
    parser.add_argument("--tls-ca", type=str, default=os.getenv("FL_TLS_CA_CERT"), help="Path to root CA cert PEM for TLS")
    args = parser.parse_args()

    run_client(
        client_id=args.bank_id,
        server_address=args.server,
        model_type=args.model,
        root_cert_path=args.tls_ca,
        local_epochs=args.local_epochs,
        lr=args.lr,
        batch_size=args.batch_size,
        seed=args.seed,
        data_dir=args.data_dir,
        max_batches=args.max_batches,
        secure_agg=args.secure_agg,
        proximal_mu=args.proximal_mu,
        rare_group_weight=args.rare_group_weight,
        identity_key_path=args.identity_key,
    )
