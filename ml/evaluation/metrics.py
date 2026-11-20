"""
Evaluation Metrics for Blood Demand Forecasting.

Implements standard healthcare forecasting benchmarks:
- MAE (Mean Absolute Error) in direct units of blood bags.
- RMSE (Root Mean Squared Error) penalizing extreme supply stockout misses.
- WAPE (Weighted Absolute Percentage Error) avoiding division-by-zero on rare blood groups.
"""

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


def evaluate_forecast(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """
    Evaluates multi-step forecasts globally and per horizon step.
    y_true shape: (N, H)
    y_pred shape: (N, H)
    """
    # Clip predictions to non-negative (demand cannot be negative)
    y_pred_clipped = np.clip(y_pred, 0.0, None)

    overall_mae = compute_mae(y_true, y_pred_clipped)
    overall_rmse = compute_rmse(y_true, y_pred_clipped)
    overall_wape = compute_wape(y_true, y_pred_clipped)

    horizon = y_true.shape[1] if len(y_true.shape) > 1 else 1
    step_metrics = {}

    if horizon > 1:
        for step in range(horizon):
            y_t_step = y_true[:, step]
            y_p_step = y_pred_clipped[:, step]
            step_metrics[f"day_{step+1}"] = {
                "mae": round(compute_mae(y_t_step, y_p_step), 3),
                "rmse": round(compute_rmse(y_t_step, y_p_step), 3),
                "wape": round(compute_wape(y_t_step, y_p_step), 2),
            }

    return {
        "mae": round(overall_mae, 3),
        "rmse": round(overall_rmse, 3),
        "wape_percent": round(overall_wape, 2),
        "horizon_days": horizon,
        "sample_count": len(y_true),
        "per_step_metrics": step_metrics
    }
