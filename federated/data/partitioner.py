"""
Phase 9 — Heterogeneous / Non-IID Federated Data Partitioner & Statistics.

Supports research partitioning modes while strictly keeping raw per-bank CSVs
isolated under separate client directories:
- NATURAL_NON_IID : existing bank-specific operational partitions (default)
- IID             : uniform random split across participating banks
- LABEL_SKEW      : Dirichlet/weighted blood-group distribution skew
- QUANTITY_SKEW   : imbalanced dataset sizes across banks (e.g. 55% / 30% / 15%)
- TEMPORAL_SKEW   : staggered chronological windows across banks
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CLIENT_DIR = REPO_ROOT / "ml" / "data" / "federated_clients"
PARTITIONS_OUT_ROOT = REPO_ROOT / "federated" / "runtime" / "partitions"
BANK_IDS = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]
RARE_GROUPS = {"A-", "B-", "AB-", "O-"}
PARTITION_MODES = ("NATURAL_NON_IID", "IID", "LABEL_SKEW", "QUANTITY_SKEW", "TEMPORAL_SKEW")


def _detect_group_cols(df: pd.DataFrame) -> List[str]:
    return sorted(c for c in df.columns if c.startswith("blood_group_"))


def compute_client_heterogeneity_stats(base_dir: Optional[str] = None) -> Dict[str, Any]:
    """Computes genuine data heterogeneity statistics from each bank's isolated train.csv."""
    root = Path(base_dir) if base_dir else DEFAULT_CLIENT_DIR
    clients: List[Dict[str, Any]] = []
    distributions: Dict[str, Dict[str, float]] = {}

    for bid in BANK_IDS:
        train_path = root / bid / "train.csv"
        if not train_path.exists():
            continue
        df = pd.read_csv(train_path)
        n_rows = int(len(df))
        demand = pd.to_numeric(df.get("daily_demand_units", pd.Series(dtype=float)), errors="coerce").fillna(0.0)
        supply = pd.to_numeric(df.get("daily_supply_units", pd.Series(dtype=float)), errors="coerce").fillna(0.0)
        zero_day_frac = float((demand <= 0).mean()) if n_rows > 0 else 0.0

        group_cols = _detect_group_cols(df)
        bg_dist: Dict[str, float] = {}
        bg_counts: Dict[str, int] = {}
        rare_rows = 0
        for g_col in group_cols:
            code = g_col.replace("blood_group_", "", 1)
            cnt = int((df[g_col] == 1).sum())
            bg_counts[code] = cnt
            bg_dist[code] = round(cnt / max(n_rows, 1), 4)
            if code in RARE_GROUPS:
                rare_rows += cnt

        distributions[bid] = bg_dist
        date_min = str(df["date"].min()) if "date" in df.columns and n_rows > 0 else None
        date_max = str(df["date"].max()) if "date" in df.columns and n_rows > 0 else None

        clients.append({
            "bank_id": bid,
            "train_rows": n_rows,
            "mean_daily_demand": round(float(demand.mean()), 3) if n_rows > 0 else 0.0,
            "std_daily_demand": round(float(demand.std(ddof=0)), 3) if n_rows > 0 else 0.0,
            "mean_daily_supply": round(float(supply.mean()), 3) if n_rows > 0 else 0.0,
            "zero_demand_fraction": round(zero_day_frac, 4),
            "rare_group_fraction": round(rare_rows / max(n_rows, 1), 4),
            "date_start": date_min,
            "date_end": date_max,
            "blood_group_counts": bg_counts,
            "blood_group_distribution": bg_dist,
        })

    # Compute mean pairwise L1 distribution distance across banks (0 = IID, >0 = skewed)
    l1_pairs: List[float] = []
    bids = list(distributions.keys())
    for i in range(len(bids)):
        for j in range(i + 1, len(bids)):
            d1, d2 = distributions[bids[i]], distributions[bids[j]]
            keys = set(d1.keys()) | set(d2.keys())
            l1_pairs.append(sum(abs(d1.get(k, 0.0) - d2.get(k, 0.0)) for k in keys) / 2.0)

    demand_means = [c["mean_daily_demand"] for c in clients if c["train_rows"] > 0]
    row_counts = [c["train_rows"] for c in clients if c["train_rows"] > 0]
    return {
        "base_dir": str(root),
        "available_modes": list(PARTITION_MODES),
        "clients": clients,
        "summary": {
            "total_train_rows": int(sum(row_counts)),
            "label_skew_tv_distance": round(float(np.mean(l1_pairs)), 4) if l1_pairs else 0.0,
            "quantity_imbalance_ratio": (
                round(float(max(row_counts) / max(min(row_counts), 1)), 3) if row_counts else 1.0
            ),
            "demand_heterogeneity_spread": (
                round(float(max(demand_means) - min(demand_means)), 3) if demand_means else 0.0
            ),
        },
    }


def generate_partitioned_datasets(
    mode: str = "NATURAL_NON_IID",
    seed: int = 42,
    alpha: float = 0.5,
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Creates isolated per-bank train/val/test CSV folders for the selected partitioning mode
    without modifying the canonical `ml/data/federated_clients/` baseline partitions.
    """
    mode = str(mode or "NATURAL_NON_IID").upper()
    if mode not in PARTITION_MODES:
        raise ValueError(f"Unsupported partition mode '{mode}'. Choose from {PARTITION_MODES}.")

    if mode == "NATURAL_NON_IID":
        return {"mode": mode, "output_dir": str(DEFAULT_CLIENT_DIR), "stats": compute_client_heterogeneity_stats()}

    rng = np.random.default_rng(int(seed))
    out_root = Path(output_dir) if output_dir else (PARTITIONS_OUT_ROOT / mode.lower())
    out_root.mkdir(parents=True, exist_ok=True)

    # Load all source train CSVs into a temporary staging pool ONLY inside the offline research generator
    frames = []
    for bid in BANK_IDS:
        p = DEFAULT_CLIENT_DIR / bid / "train.csv"
        if p.exists():
            frames.append(pd.read_csv(p))
    if not frames:
        raise FileNotFoundError(f"No source client train.csv files found in {DEFAULT_CLIENT_DIR}.")
    full_df = pd.concat(frames, ignore_index=True)
    group_cols = _detect_group_cols(full_df)

    # Assign row indices per bank according to requested heterogeneity strategy
    assigned: Dict[str, List[int]] = {bid: [] for bid in BANK_IDS}
    if mode == "IID":
        perm = rng.permutation(len(full_df))
        chunks = np.array_split(perm, len(BANK_IDS))
        for bid, ch in zip(BANK_IDS, chunks):
            assigned[bid] = ch.tolist()
    elif mode == "QUANTITY_SKEW":
        perm = rng.permutation(len(full_df))
        n = len(perm)
        cuts = [int(0.55 * n), int(0.85 * n)]
        assigned[BANK_IDS[0]] = perm[: cuts[0]].tolist()
        assigned[BANK_IDS[1]] = perm[cuts[0] : cuts[1]].tolist()
        assigned[BANK_IDS[2]] = perm[cuts[1] :].tolist()
    elif mode == "LABEL_SKEW":
        for g_col in group_cols:
            idxs = full_df.index[full_df[g_col] == 1].to_numpy()
            rng.shuffle(idxs)
            props = rng.dirichlet(np.full(len(BANK_IDS), max(0.1, float(alpha))))
            splits = (np.cumsum(props)[:-1] * len(idxs)).astype(int)
            for bid, chunk in zip(BANK_IDS, np.split(idxs, splits)):
                assigned[bid].extend(chunk.tolist())
    elif mode == "TEMPORAL_SKEW":
        dates = sorted(full_df["date"].astype(str).unique())
        n_d = len(dates)
        windows = [
            set(dates[: int(0.60 * n_d)]),
            set(dates[int(0.20 * n_d) : int(0.80 * n_d)]),
            set(dates[int(0.40 * n_d) :]),
        ]
        date_series = full_df["date"].astype(str)
        for bid, win in zip(BANK_IDS, windows):
            assigned[bid] = full_df.index[date_series.isin(win)].tolist()

    for bid in BANK_IDS:
        b_dir = out_root / bid
        b_dir.mkdir(parents=True, exist_ok=True)
        sub_df = full_df.iloc[assigned[bid]].copy()
        if "date" in sub_df.columns:
            sub_df = sub_df.sort_values("date")
        sub_df.to_csv(b_dir / "train.csv", index=False)
        # Preserve each bank's own val/test holdouts for consistent evaluation
        for split_name in ("val.csv", "test.csv"):
            src = DEFAULT_CLIENT_DIR / bid / split_name
            dst = b_dir / split_name
            if src.exists() and not dst.exists():
                dst.write_bytes(src.read_bytes())

    stats = compute_client_heterogeneity_stats(str(out_root))
    meta = {"mode": mode, "seed": int(seed), "alpha": float(alpha), "output_dir": str(out_root), "stats": stats}
    (out_root / "partition_config.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta
