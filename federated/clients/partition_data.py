"""
Federated Client Dataset Partitioner.

Partitions the processed demand forecasting dataset into strictly isolated
per-client directories, simulating physically decentralized data silos for:
1. BB-METRO-01: Metro Central Blood Bank (High-Volume Urban Center)
2. BB-HERITAGE-02: Heritage Regional Blood Bank (Suburban Community Center)
3. BB-APEX-03: Apex Regional Transfusion Center (Specialized Trauma & Surgery Center)

Guarantees:
- Physical data separation: each blood bank's records reside in a distinct folder.
- No client can access or load another client's records.
- Server has zero access to client training records.
"""

import os
import json
import pandas as pd

BANK_MAPPING = {
    "Metro Central Blood Bank": "BB-METRO-01",
    "Heritage Regional Blood Bank": "BB-HERITAGE-02",
    "Apex Regional Transfusion Center": "BB-APEX-03"
}

def partition_datasets(
    source_dir: str = "ml/data/processed",
    target_base_dir: str = "ml/data/federated_clients"
):
    print("=" * 70)
    print("Partitioning processed dataset into isolated Federated Client silos...")
    print("=" * 70)

    splits = ["train", "val", "test"]
    partition_summary = {}

    for bank_name, bank_id in BANK_MAPPING.items():
        bank_dir = os.path.join(target_base_dir, bank_id)
        os.makedirs(bank_dir, exist_ok=True)
        partition_summary[bank_id] = {
            "blood_bank_id": bank_id,
            "blood_bank_name": bank_name,
            "directory": bank_dir,
            "splits": {}
        }

    for split in splits:
        source_path = os.path.join(source_dir, f"{split}.csv")
        if not os.path.exists(source_path):
            raise FileNotFoundError(f"Source file {source_path} does not exist.")

        print(f"Reading {source_path}...")
        df = pd.read_csv(source_path)

        for bank_name, bank_id in BANK_MAPPING.items():
            bank_dir = os.path.join(target_base_dir, bank_id)
            client_split_df = df[df["blood_bank_name"] == bank_name].copy()
            dest_path = os.path.join(bank_dir, f"{split}.csv")
            client_split_df.to_csv(dest_path, index=False)

            partition_summary[bank_id]["splits"][split] = {
                "num_rows": len(client_split_df),
                "file_path": dest_path,
                "file_size_bytes": os.path.getsize(dest_path)
            }
            print(f"  [{bank_id}] Saved {split}.csv -> {len(client_split_df):,} rows ({os.path.getsize(dest_path) / 1024:.1f} KB)")

    # Save partition metadata in target directory
    meta_path = os.path.join(target_base_dir, "partition_metadata.json")
    with open(meta_path, "w") as f:
        json.dump(partition_summary, f, indent=2)

    print("\nFederated client partitioning complete.")
    print(f"Manifest saved to: {meta_path}")
    return partition_summary

if __name__ == "__main__":
    partition_datasets()
