"""
Evaluation Metrics for Blood Demand Forecasting.

Implements standard healthcare forecasting benchmarks:
- MAE (Mean Absolute Error) in direct units of blood bags.
- RMSE (Root Mean Squared Error) penalizing extreme supply stockout misses.
- MAPE (Mean Absolute Percentage Error) strictly masked to y_true > 0 to avoid
  division-by-zero distortion on rare zero-demand blood groups (with valid count).
- WAPE (Weighted Absolute Percentage Error) robust to zero-demand instances.
- R² (Coefficient of Determination) against test-set mean baseline.
"""

from typing import Optional, Tuple
import numpy as np


def compute_mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean Absolute Error."""
    return float(np.mean(np.abs(y_true - y_pred)))


def compute_rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Root Mean Squared Error."""
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def compute_wape(y_true: np.ndarray, y_pred: np.ndarray, epsilon: float = 1e-5) -> float:
    """
    Weighted Absolute Percentage Error (WAPE).
    WAPE = (sum |y - y_hat|) / (sum y + epsilon) * 100%
    Robust to zero-demand instances common in rare groups (AB-).
    """
    total_abs_error = np.sum(np.abs(y_true - y_pred))
    total_actual = np.sum(y_true)
    if total_actual == 0:
        return 0.0
    return float((total_abs_error / (total_actual + epsilon)) * 100.0)


def compute_mape(y_true: np.ndarray, y_pred: np.ndarray) -> Tuple[Optional[float], int]:
    """
    Mean Absolute Percentage Error (MAPE) computed strictly on y_true > 0 observations.
    Returns (mape_percent_or_None, valid_nonzero_count).
    """
    y_t = np.asarray(y_true, dtype=np.float64).ravel()
    y_p = np.asarray(y_pred, dtype=np.float64).ravel()
    mask = y_t > 0
    valid_count = int(np.sum(mask))
    if valid_count == 0:
        return None, 0
    pct_err = np.abs((y_t[mask] - y_p[mask]) / y_t[mask]) * 100.0
    return float(np.mean(pct_err)), valid_count


def compute_r2(y_true: np.ndarray, y_pred: np.ndarray) -> Optional[float]:
    """
    Coefficient of Determination (R²). Returns None when target variance is zero.
    """
    y_t = np.asarray(y_true, dtype=np.float64).ravel()
    y_p = np.asarray(y_pred, dtype=np.float64).ravel()
    ss_tot = float(np.sum((y_t - np.mean(y_t)) ** 2))
    if ss_tot <= 1e-12:
        return None
    ss_res = float(np.sum((y_t - y_p) ** 2))
    return float(1.0 - (ss_res / ss_tot))


def evaluate_forecast(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """
    Evaluates multi-step forecasts globally and per horizon step.
    y_true shape: (N, H) or (N,)
    y_pred shape: (N, H) or (N,)
    """
    y_true = np.asarray(y_true, dtype=np.float64)
    y_pred_clipped = np.clip(np.asarray(y_pred, dtype=np.float64), 0.0, None)

    overall_mae = compute_mae(y_true, y_pred_clipped)
    overall_rmse = compute_rmse(y_true, y_pred_clipped)
    overall_wape = compute_wape(y_true, y_pred_clipped)
    overall_mape, mape_valid_count = compute_mape(y_true, y_pred_clipped)
    overall_r2 = compute_r2(y_true, y_pred_clipped)

    horizon = y_true.shape[1] if len(y_true.shape) > 1 else 1
    step_metrics = {}

    if horizon > 1:
        for step in range(horizon):
            y_t_step = y_true[:, step]
            y_p_step = y_pred_clipped[:, step]
            s_mape, s_cnt = compute_mape(y_t_step, y_p_step)
            s_r2 = compute_r2(y_t_step, y_p_step)
            step_metrics[f"day_{step+1}"] = {
                "mae": round(compute_mae(y_t_step, y_p_step), 3),
                "rmse": round(compute_rmse(y_t_step, y_p_step), 3),
                "wape": round(compute_wape(y_t_step, y_p_step), 2),
                "mape_percent": round(s_mape, 2) if s_mape is not None else None,
                "mape_valid_count": s_cnt,
                "r2_score": round(s_r2, 4) if s_r2 is not None else None,
            }

    return {
        "mae": round(overall_mae, 3),
        "rmse": round(overall_rmse, 3),
        "mape_percent": round(overall_mape, 2) if overall_mape is not None else None,
        "mape_valid_count": mape_valid_count,
        "wape_percent": round(overall_wape, 2),
        "r2_score": round(overall_r2, 4) if overall_r2 is not None else None,
        "horizon_days": horizon,
        "sample_count": int(len(y_true)),
        "per_step_metrics": step_metrics,
    }
