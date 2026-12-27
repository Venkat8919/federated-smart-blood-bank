"""
Phase 9 — Personalized Federated Forecasting (Local Fine-Tuning & Rare-Group Metrics).

Takes a verified global federated checkpoint and performs privacy-preserving local
fine-tuning STRICTLY on one blood bank's own isolated train.csv partition. Evaluates
both Global and Personalized models side-by-side on that bank's held-out test.csv,
including per-blood-group metrics and explicit low-data warnings for rare groups.
"""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.utils.data import DataLoader, TensorDataset

from federated.clients.data_loader import IsolatedClientDataLoader
from ml.evaluation.metrics import evaluate_forecast
from ml.models.gru import DemandGRU
from ml.models.lstm import DemandLSTM
from ml.training.dataset import extract_sliding_windows_for_series

REPO_ROOT = Path(__file__).resolve().parents[2]
PERSONALIZED_DIR = REPO_ROOT / "federated" / "checkpoints" / "personalized"
RARE_GROUPS = {"A-", "B-", "AB-", "O-"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _confidence_for_group(bg_code: str, sample_count: int, r2: Optional[float]) -> Dict[str, Any]:
    is_rare = bg_code in RARE_GROUPS
    if is_rare or sample_count < 100 or (r2 is not None and r2 < 0.2):
        return {
            "confidence_tier": "LOW",
            "low_data_warning": True,
            "warning_message": (
                f"Rare/sparse demand group ({bg_code}): limited non-zero demand days; "
                "interpret forecasts with wider safety buffers."
            ),
        }
    if r2 is not None and r2 < 0.65:
        return {"confidence_tier": "MEDIUM", "low_data_warning": False, "warning_message": ""}
    return {"confidence_tier": "HIGH", "low_data_warning": False, "warning_message": ""}


def _eval_model_on_bank_test(
    model: nn.Module,
    loader: IsolatedClientDataLoader,
    target_mean: float,
    target_std: float,
) -> Dict[str, Any]:
    test_csv = Path(loader.client_dir) / "test.csv"
    df = pd.read_csv(test_csv)
    df["date"] = pd.to_datetime(df["date"])
    group_cols = sorted(c for c in df.columns if c.startswith("blood_group_"))
    comp_cols = [c for c in df.columns if c.startswith("blood_component_")]
    series_keys = group_cols + comp_cols

    all_X, all_y = [], []
    per_group: List[Dict[str, Any]] = []
    model.eval()

    for g_col in group_cols:
        code = g_col.replace("blood_group_", "", 1)
        sub = df[df[g_col] == 1]
        g_X, g_y = [], []
        for _, sdf in sub.groupby(series_keys, sort=False):
            ss = sdf.sort_values("date").reset_index(drop=True)
            Xs, _ys, yr, _Xt = extract_sliding_windows_for_series(
                ss, loader.feature_columns, seq_len=loader.seq_len, horizon=loader.horizon
            )
            if Xs is not None and len(Xs) > 0:
                g_X.append(Xs)
                g_y.append(yr)
        if not g_X:
            continue
        X_arr = np.concatenate(g_X, axis=0)
        y_arr = np.concatenate(g_y, axis=0)
        all_X.append(X_arr)
        all_y.append(y_arr)
        with torch.no_grad():
            ps = model(torch.from_numpy(X_arr.astype(np.float32))).cpu().numpy()
        pr = np.maximum(0.0, ps * target_std + target_mean)
        m = evaluate_forecast(y_arr, pr)
        r2 = round(float(m["r2_score"]), 4) if m.get("r2_score") is not None else None
        conf = _confidence_for_group(code, int(len(X_arr)), r2)
        per_group.append({
            "blood_group": code,
            "sample_count": int(len(X_arr)),
            "mae": round(float(m["mae"]), 3),
            "rmse": round(float(m["rmse"]), 3),
            "wape_percent": round(float(m.get("wape_percent", 0.0)), 2),
            "r2_score": r2,
            **conf,
        })

    if not all_X:
        return {"overall": {}, "per_group": []}

    X_tot = np.concatenate(all_X, axis=0)
    y_tot = np.concatenate(all_y, axis=0)
    with torch.no_grad():
        ps = model(torch.from_numpy(X_tot.astype(np.float32))).cpu().numpy()
    pr = np.maximum(0.0, ps * target_std + target_mean)
    ov = evaluate_forecast(y_tot, pr)
    return {
        "overall": {
            "sample_count": int(len(X_tot)),
            "mae": round(float(ov["mae"]), 3),
            "rmse": round(float(ov["rmse"]), 3),
            "wape_percent": round(float(ov.get("wape_percent", 0.0)), 2),
            "r2_score": round(float(ov["r2_score"]), 4) if ov.get("r2_score") is not None else None,
        },
        "per_group": per_group,
    }


def personalize_model_for_bank(
    bank_id: str,
    global_checkpoint_path: Optional[str] = None,
    model_type: str = "lstm",
    local_epochs: int = 2,
    lr: float = 3e-4,
    rare_group_weight: float = 2.0,
    proximal_mu: float = 0.01,
    data_base_dir: Optional[str] = None,
    max_batches: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Fine-tunes the global federated checkpoint on ONE bank's isolated local dataset
    with optional FedProx regularization and rare blood-group sample weighting.
    """
    mt = str(model_type or "lstm").lower()
    ckpt_path = Path(
        global_checkpoint_path
        or (REPO_ROOT / "federated" / "checkpoints" / f"global_fedavg_{mt}.pt")
    )
    if not ckpt_path.exists():
        raise FileNotFoundError(f"Global checkpoint not found: {ckpt_path}")

    loader = IsolatedClientDataLoader(client_id=bank_id, base_dir=data_base_dir, batch_size=128)
    input_dim = len(loader.feature_columns)

    def _build():
        if mt == "gru":
            return DemandGRU(input_dim=input_dim, hidden_dim=48, num_layers=2, output_dim=7, dropout=0.2)
        return DemandLSTM(input_dim=input_dim, hidden_dim=64, num_layers=2, output_dim=7, dropout=0.2)

    state_dict = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    global_sha = _sha256_file(ckpt_path)

    model = _build()
    model.load_state_dict(state_dict, strict=True)
    global_eval = _eval_model_on_bank_test(model, loader, loader.target_mean, loader.target_std)

    # Snapshot global params for optional FedProx anchoring during local adaptation
    global_params = [p.detach().clone() for p in model.parameters()]

    # Build weighted local training set (up-weights rare Rh-negative groups)
    X_tr, y_sc, y_raw = loader._build_windows_for_file("train.csv")
    weights = loader.get_train_weights(rare_group_weight=rare_group_weight)
    ds = TensorDataset(
        torch.from_numpy(X_tr.astype(np.float32)),
        torch.from_numpy(y_sc.astype(np.float32)),
        torch.from_numpy(weights.astype(np.float32)),
    )
    dl = DataLoader(ds, batch_size=128, shuffle=True)

    optimizer = AdamW(model.parameters(), lr=float(lr), weight_decay=1e-4)
    criterion = nn.SmoothL1Loss(beta=1.0, reduction="none")
    model.train()

    for _epoch in range(max(1, int(local_epochs))):
        for b_idx, (xb, yb, wb) in enumerate(dl):
            if max_batches is not None and b_idx >= int(max_batches):
                break
            optimizer.zero_grad()
            preds = model(xb)
            per_elem = criterion(preds, yb).mean(dim=1)
            loss = (per_elem * wb).mean()
            if proximal_mu > 0.0:
                prox = sum(((p - gp) ** 2).sum() for p, gp in zip(model.parameters(), global_params))
                loss = loss + 0.5 * float(proximal_mu) * prox
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()

    pers_eval = _eval_model_on_bank_test(model, loader, loader.target_mean, loader.target_std)

    out_dir = PERSONALIZED_DIR / bank_id
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"personalized_{mt}_{bank_id}_{ts}.pt"
    torch.save(model.state_dict(), out_path)
    pers_sha = _sha256_file(out_path)

    g_mae = global_eval["overall"].get("mae")
    p_mae = pers_eval["overall"].get("mae")
    improvement = round(float(g_mae - p_mae), 3) if (g_mae is not None and p_mae is not None) else None

    result = {
        "bank_id": bank_id,
        "model_type": mt,
        "global_checkpoint_path": str(ckpt_path),
        "global_checkpoint_sha256": global_sha,
        "personalized_checkpoint_path": str(out_path),
        "personalized_checkpoint_sha256": pers_sha,
        "local_epochs": int(local_epochs),
        "lr": float(lr),
        "rare_group_weight": float(rare_group_weight),
        "proximal_mu": float(proximal_mu),
        "global_eval": global_eval,
        "personalized_eval": pers_eval,
        "mae_improvement": improvement,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    meta_path = out_dir / f"personalized_{mt}_{bank_id}_{ts}_meta.json"
    meta_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
