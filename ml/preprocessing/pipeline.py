"""
Preprocessing and Feature Engineering Pipeline for Blood Demand Forecasting.

Handles:
- Clinically sound missing value imputation (forward fill and series medians).
- Autoregressive lag feature construction (1, 2, 3, 7, 14, 21, 30 days).
- Rolling window statistical aggregations (7d, 14d, 30d means/stds) strictly shifted to avoid lookahead.
- Cyclical temporal transformations (sine/cosine for day-of-week, month, day-of-year).
- Clinical interaction ratios (fulfillment ratio, stockout vulnerability, epidemic multipliers).
- Categorical one-hot feature encoding.
"""

import numpy as np
import pandas as pd


def handle_missing_values(df: pd.DataFrame) -> pd.DataFrame:
    """
    Imputes missing values with clinical validity:
    - hospital_bed_occupancy_rate: forward fill within each blood_bank_id, then overall median.
    - daily_supply_units: median grouped by (blood_bank_id, blood_group, blood_component, day_of_week).
    """
    df = df.copy()

    # Sort strictly chronologically
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(by=["blood_bank_id", "blood_group", "blood_component", "date"]).reset_index(drop=True)

    # 1. hospital_bed_occupancy_rate forward-fill per blood bank
    df["hospital_bed_occupancy_rate"] = df.groupby("blood_bank_id")["hospital_bed_occupancy_rate"].transform(
        lambda s: s.ffill().bfill()
    )
    # Fallback to general median if any remain
    if df["hospital_bed_occupancy_rate"].isna().any():
        df["hospital_bed_occupancy_rate"] = df["hospital_bed_occupancy_rate"].fillna(df["hospital_bed_occupancy_rate"].median())

    # 2. daily_supply_units grouped median imputation
    supply_group_medians = df.groupby(["blood_bank_id", "blood_group", "blood_component", "day_of_week"])["daily_supply_units"].transform("median")
    df["daily_supply_units"] = df["daily_supply_units"].fillna(supply_group_medians)
    if df["daily_supply_units"].isna().any():
        df["daily_supply_units"] = df["daily_supply_units"].fillna(df["daily_supply_units"].median())

    return df


def engineer_autoregressive_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Constructs autoregressive lags and rolling statistics for each individual time series.
    IMPORTANT: All rolling windows and lags are computed strictly on historical data prior
    to day t (using .shift(1)) to prevent target leakage.
    """
    df = df.copy()
    grouped = df.groupby(["blood_bank_id", "blood_group", "blood_component"])

    # Autoregressive demand lags
    for lag in [1, 2, 3, 7, 14, 21, 30]:
        df[f"demand_lag_{lag}"] = grouped["daily_demand_units"].shift(lag)

    # Autoregressive supply lags
    for lag in [1, 7]:
        df[f"supply_lag_{lag}"] = grouped["daily_supply_units"].shift(lag)

    # Rolling statistics over past historical demand strictly shifted by 1
    shifted_demand = grouped["daily_demand_units"].shift(1)

    # 7-day rolling statistics
    df["roll_mean_7d"] = grouped["daily_demand_units"].transform(lambda s: s.shift(1).rolling(7, min_periods=7).mean())
    df["roll_std_7d"] = grouped["daily_demand_units"].transform(lambda s: s.shift(1).rolling(7, min_periods=7).std().fillna(0.0))
    df["roll_min_7d"] = grouped["daily_demand_units"].transform(lambda s: s.shift(1).rolling(7, min_periods=7).min())
    df["roll_max_7d"] = grouped["daily_demand_units"].transform(lambda s: s.shift(1).rolling(7, min_periods=7).max())

    # 14-day rolling statistics
    df["roll_mean_14d"] = grouped["daily_demand_units"].transform(lambda s: s.shift(1).rolling(14, min_periods=14).mean())
    df["roll_std_14d"] = grouped["daily_demand_units"].transform(lambda s: s.shift(1).rolling(14, min_periods=14).std().fillna(0.0))

    # 30-day rolling statistics
    df["roll_mean_30d"] = grouped["daily_demand_units"].transform(lambda s: s.shift(1).rolling(30, min_periods=30).mean())
    df["roll_std_30d"] = grouped["daily_demand_units"].transform(lambda s: s.shift(1).rolling(30, min_periods=30).std().fillna(0.0))

    return df


def engineer_temporal_and_clinical_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Adds cyclical trigonometric coordinates, clinical fulfillment ratios, and risk indices.
    """
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])

    # Cyclical day of week (0 to 6)
    dow = df["date"].dt.day_of_week
    df["dow_sin"] = np.sin(2 * np.pi * dow / 7.0)
    df["dow_cos"] = np.cos(2 * np.pi * dow / 7.0)

    # Cyclical month (1 to 12)
    month = df["date"].dt.month
    df["month_sin"] = np.sin(2 * np.pi * (month - 1) / 12.0)
    df["month_cos"] = np.cos(2 * np.pi * (month - 1) / 12.0)

    # Cyclical day of year (1 to 365.25)
    doy = df["date"].dt.day_of_year
    df["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    df["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)

    df["is_weekend"] = (dow >= 5).astype(int)

    # Clinical fulfillment ratio
    df["fulfillment_ratio"] = df["num_fulfilled_requests"] / (df["num_requests"] + 1e-5)
    df["fulfillment_ratio"] = df["fulfillment_ratio"].clip(0.0, 1.0)

    # Stockout risk index: ratio of 7-day trailing demand to available stock
    df["stockout_risk_index"] = (df["roll_mean_7d"].fillna(df["daily_demand_units"]) + 1.0) / (df["available_allocatable_units"] + 1.0)

    # Net supply-demand gap from preceding day
    df["net_gap_lag1"] = df["supply_lag_1"] - df["demand_lag_1"]

    # Platelet dengue epidemic interaction
    is_platelet = (df["blood_component"] == "PLATELETS").astype(float)
    df["platelet_dengue_surge"] = df["dengue_epidemic_index"] * is_platelet

    return df


def encode_categorical_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Performs one-hot encoding on categorical columns.
    """
    df = df.copy()
    cat_cols = ["blood_bank_id", "blood_group", "blood_component", "season"]
    df = pd.get_dummies(df, columns=cat_cols, drop_first=False, dtype=int)
    return df


def run_pipeline(raw_df: pd.DataFrame, drop_warmup: bool = True) -> pd.DataFrame:
    """
    Runs full preprocessing and feature engineering pipeline.
    """
    print("1. Handling missing values with clinical imputation...")
    df = handle_missing_values(raw_df)

    print("2. Engineering autoregressive lag and rolling window features...")
    df = engineer_autoregressive_features(df)

    print("3. Engineering cyclical calendar and clinical interaction ratios...")
    df = engineer_temporal_and_clinical_features(df)

    if drop_warmup:
        # Drop the initial 30 days per series where 30-day lags/rolling are NaN
        before_len = len(df)
        df = df.dropna(subset=["demand_lag_30", "roll_mean_30d"]).reset_index(drop=True)
        print(f"Dropped {before_len - len(df):,} warm-up initialization rows. Retained {len(df):,} rows.")

    print("4. Encoding categorical features (one-hot)...")
    df = encode_categorical_features(df)

    print(f"Feature engineering pipeline completed. Total features: {df.shape[1]}")
    return df
