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
    model_type: str = "lstm"
):
    print(f"Starting Flower Client for Blood Bank '{client_id}' connecting to {server_address}...")
    client = create_client(client_id=client_id, model_type=model_type)

    # Use standard Flower client connection
    fl.client.start_client(
        server_address=server_address,
        client=client.to_client()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start Federated Blood Bank Client")
    parser.add_argument("--bank-id", type=str, required=True, choices=["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"], help="Blood bank node ID")
    parser.add_argument("--server", type=str, default="127.0.0.1:8080", help="Flower server gRPC address")
    parser.add_argument("--model", type=str, default="lstm", choices=["lstm", "gru"], help="Model architecture")
    args = parser.parse_args()

    run_client(
        client_id=args.bank_id,
        server_address=args.server,
        model_type=args.model
    )
