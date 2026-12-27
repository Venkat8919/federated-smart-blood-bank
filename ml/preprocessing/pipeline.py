"""
Preprocessing and Feature Engineering Pipeline for Blood Demand Forecasting.

Handles:
- Anti-leakage missing value imputation via TrainingImputer (fit strictly on training data;
  causal forward-fill only with zero backward-fill / zero future median leakage).
- Autoregressive lag feature construction (1, 2, 3, 7, 14, 21, 30 days).
- Rolling window statistical aggregations (7d, 14d, 30d means/stds) strictly shifted to avoid lookahead.
- Cyclical temporal transformations (sine/cosine for day-of-week, month, day-of-year).
- Clinical interaction ratios (fulfillment ratio, stockout vulnerability, epidemic multipliers).
- Consistent categorical one-hot feature encoding.
"""

from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd


CATEGORICAL_COLUMNS = ["blood_bank_id", "blood_group", "blood_component", "season"]
SUPPLY_GROUP_KEYS = ["blood_bank_id", "blood_group", "blood_component", "day_of_week"]


class TrainingImputer:
    """
    Leak-free imputer that fits ALL median statistics strictly on the training split.

    - hospital_bed_occupancy_rate: strictly causal forward-fill sorted by
      (blood_bank_id, date, blood_group, blood_component) — NEVER uses .bfill() —
      seeded optionally with the last observed historical value from the preceding split,
      falling back to the training-set bank median then global training median.
    - daily_supply_units: grouped median by
      (blood_bank_id, blood_group, blood_component, day_of_week) computed strictly on
      the training split, falling back to the training-set global median.
    """

    def __init__(self):
        self.is_fitted: bool = False
        self.fitted_on_rows: int = 0
        self.train_date_min: Optional[str] = None
        self.train_date_max: Optional[str] = None
        self.supply_group_medians: Optional[pd.Series] = None
        self.supply_global_median: float = 0.0
        self.occupancy_bank_medians: Optional[pd.Series] = None
        self.occupancy_global_median: float = 0.0
        self.last_occupancy_by_bank: Dict[str, float] = {}

    def fit(self, train_df: pd.DataFrame) -> "TrainingImputer":
        df = train_df.copy()
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values(
            by=["blood_bank_id", "date", "blood_group", "blood_component"]
        ).reset_index(drop=True)

        self.supply_group_medians = df.groupby(SUPPLY_GROUP_KEYS)["daily_supply_units"].median()
        raw_supply_med = df["daily_supply_units"].median()
        self.supply_global_median = 0.0 if pd.isna(raw_supply_med) else float(raw_supply_med)

        self.occupancy_bank_medians = df.groupby("blood_bank_id")["hospital_bed_occupancy_rate"].median()
        raw_occ_med = df["hospital_bed_occupancy_rate"].median()
        self.occupancy_global_median = 0.0 if pd.isna(raw_occ_med) else float(raw_occ_med)

        # Record last observed (non-null) occupancy per bank at end of training split
        self.last_occupancy_by_bank = {}
        for bank_id, grp in df.groupby("blood_bank_id", sort=False):
            non_null = grp["hospital_bed_occupancy_rate"].dropna()
            if len(non_null) > 0:
                self.last_occupancy_by_bank[bank_id] = float(non_null.iloc[-1])

        self.fitted_on_rows = int(len(df))
        self.train_date_min = df["date"].min().strftime("%Y-%m-%d") if len(df) else None
        self.train_date_max = df["date"].max().strftime("%Y-%m-%d") if len(df) else None
        self.is_fitted = True
        return self

    def transform_with_state(
        self,
        df: pd.DataFrame,
        prev_occupancy_state: Optional[Dict[str, float]] = None,
    ) -> Tuple[pd.DataFrame, Dict[str, float]]:
        if not self.is_fitted:
            raise RuntimeError("TrainingImputer must be fit on training data before calling transform().")

        out = df.copy()
        out["date"] = pd.to_datetime(out["date"])

        # 1. Strictly causal forward-fill of bank-level hospital_bed_occupancy_rate (NO bfill!)
        out = out.sort_values(
            by=["blood_bank_id", "date", "blood_group", "blood_component"]
        ).reset_index(drop=True)

        seed_state = prev_occupancy_state if prev_occupancy_state is not None else {}
        end_state: Dict[str, float] = dict(seed_state)

        occ_series = out["hospital_bed_occupancy_rate"].copy()
        for bank_id, idx in out.groupby("blood_bank_id", sort=False).groups.items():
            bank_vals = occ_series.loc[idx].ffill()
            # Seed leading NaNs strictly from preceding historical split state (if provided)
            if bank_id in seed_state:
                bank_vals = bank_vals.fillna(seed_state[bank_id])
            # Fallback strictly to training-set medians (bank median -> global train median)
            if bank_vals.isna().any():
                bank_med = self.occupancy_bank_medians.get(bank_id, np.nan)
                fallback = self.occupancy_global_median if pd.isna(bank_med) else float(bank_med)
                bank_vals = bank_vals.fillna(fallback)
            occ_series.loc[idx] = bank_vals

            # Track last observed non-null raw value for causal carry-forward into the next split
            raw_non_null = out.loc[idx, "hospital_bed_occupancy_rate"].dropna()
            if len(raw_non_null) > 0:
                end_state[bank_id] = float(raw_non_null.iloc[-1])

        out["hospital_bed_occupancy_rate"] = occ_series

        # 2. Grouped median imputation for daily_supply_units using training medians ONLY
        out = out.sort_values(
            by=["blood_bank_id", "blood_group", "blood_component", "date"]
        ).reset_index(drop=True)

        group_idx = out.set_index(SUPPLY_GROUP_KEYS).index
        mapped_medians = pd.Series(
            group_idx.map(self.supply_group_medians), index=out.index, dtype=float
        )
        mapped_medians = mapped_medians.fillna(self.supply_global_median)
        out["daily_supply_units"] = out["daily_supply_units"].fillna(mapped_medians)

        return out, end_state

    def transform(
        self,
        df: pd.DataFrame,
        prev_occupancy_state: Optional[Dict[str, float]] = None,
    ) -> pd.DataFrame:
        transformed, _ = self.transform_with_state(df, prev_occupancy_state=prev_occupancy_state)
        return transformed

    def fit_transform(self, train_df: pd.DataFrame) -> pd.DataFrame:
        return self.fit(train_df).transform(train_df)


def handle_missing_values(
    df: pd.DataFrame,
    imputer: Optional[TrainingImputer] = None,
    prev_occupancy_state: Optional[Dict[str, float]] = None,
) -> pd.DataFrame:
    """
    Imputes missing values with strictly causal forward-fill (no bfill!) and grouped medians.
    When transforming validation/test splits, ALWAYS pass a TrainingImputer previously
    fit on the training split only.
    """
    if imputer is not None:
        return imputer.transform(df, prev_occupancy_state=prev_occupancy_state)
    local_imputer = TrainingImputer()
    return local_imputer.fit_transform(df)


def engineer_autoregressive_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Constructs autoregressive lags and rolling statistics for each individual time series.
    IMPORTANT: All rolling windows and lags are computed strictly on historical data prior
    to day t (using .shift(1)) to prevent target leakage.
    """
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(by=["blood_bank_id", "blood_group", "blood_component", "date"]).reset_index(drop=True)
    grouped = df.groupby(["blood_bank_id", "blood_group", "blood_component"])

    # Autoregressive demand lags
    for lag in [1, 2, 3, 7, 14, 21, 30]:
        df[f"demand_lag_{lag}"] = grouped["daily_demand_units"].shift(lag)

    # Autoregressive supply lags
    for lag in [1, 7]:
        df[f"supply_lag_{lag}"] = grouped["daily_supply_units"].shift(lag)

    # Rolling statistics over past historical demand strictly shifted by 1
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

    # Stockout risk index: strictly uses historical trailing demand (never day-t target!)
    df["stockout_risk_index"] = (
        df["roll_mean_7d"].fillna(df["demand_lag_1"]) + 1.0
    ) / (df["available_allocatable_units"] + 1.0)

    # Net supply-demand gap from preceding day
    df["net_gap_lag1"] = df["supply_lag_1"] - df["demand_lag_1"]

    # Platelet dengue epidemic interaction
    is_platelet = (df["blood_component"] == "PLATELETS").astype(float)
    df["platelet_dengue_surge"] = df["dengue_epidemic_index"] * is_platelet

    return df


def encode_categorical_features(
    df: pd.DataFrame,
    categories: Optional[Dict[str, List[str]]] = None,
) -> pd.DataFrame:
    """
    Performs one-hot encoding on categorical columns.
    When `categories` (learned from the training split) is provided, encodes against
    that fixed vocabulary so validation/test splits have identical column schema.
    """
    df = df.copy()
    if categories is not None:
        for col in CATEGORICAL_COLUMNS:
            df[col] = pd.Categorical(df[col], categories=categories[col])
    df = pd.get_dummies(df, columns=CATEGORICAL_COLUMNS, drop_first=False, dtype=int)
    return df


def run_leak_free_preprocessing(
    raw_df: pd.DataFrame,
    train_cutoff: str = "2026-04-01",
    val_cutoff: str = "2026-09-01",
    drop_warmup: bool = True,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, TrainingImputer]:
    """
    End-to-end leak-free preprocessing pipeline:
    1. Splits raw data strictly by calendar date FIRST.
    2. Fits TrainingImputer STRICTLY on the training split.
    3. Transforms train, then val (carrying forward only past observed occupancy),
       then test (carrying forward only past observed occupancy).
    4. Engineers strictly causal (.shift(1)) autoregressive & rolling features.
    5. One-hot encodes using categories observed in the training split only.
    6. Returns (train_processed, val_processed, test_processed, fitted_imputer).
    """
    df = raw_df.copy()
    df["date"] = pd.to_datetime(df["date"])

    train_raw = df[df["date"] < train_cutoff].copy()
    val_raw = df[(df["date"] >= train_cutoff) & (df["date"] < val_cutoff)].copy()
    test_raw = df[df["date"] >= val_cutoff].copy()

    if train_raw.empty or val_raw.empty or test_raw.empty:
        raise ValueError(
            f"Chronological split produced an empty partition "
            f"(train={len(train_raw)}, val={len(val_raw)}, test={len(test_raw)})."
        )
    assert train_raw["date"].max() < val_raw["date"].min(), "LEAKAGE DETECTED: Train overlaps Val!"
    assert val_raw["date"].max() < test_raw["date"].min(), "LEAKAGE DETECTED: Val overlaps Test!"

    # Fit imputer STRICTLY on training data
    imputer = TrainingImputer().fit(train_raw)
    train_imp, train_end_occ = imputer.transform_with_state(train_raw, prev_occupancy_state={})
    val_imp, val_end_occ = imputer.transform_with_state(val_raw, prev_occupancy_state=train_end_occ)
    test_imp, _ = imputer.transform_with_state(test_raw, prev_occupancy_state=val_end_occ)

    # Learn categorical vocabulary strictly from training split
    train_categories = {
        col: sorted(train_imp[col].dropna().astype(str).unique().tolist())
        for col in CATEGORICAL_COLUMNS
    }

    # Combine causally-imputed frames solely so .shift(1) lags at the start of val/test
    # use strictly historical preceding days (zero future leakage).
    combined = pd.concat([train_imp, val_imp, test_imp], axis=0, ignore_index=True)
    combined = engineer_autoregressive_features(combined)
    combined = engineer_temporal_and_clinical_features(combined)

    if drop_warmup:
        combined = combined.dropna(subset=["demand_lag_30", "roll_mean_30d"]).reset_index(drop=True)

    combined = encode_categorical_features(combined, categories=train_categories)

    train_out = combined[combined["date"] < train_cutoff].copy().reset_index(drop=True)
    val_out = combined[(combined["date"] >= train_cutoff) & (combined["date"] < val_cutoff)].copy().reset_index(drop=True)
    test_out = combined[combined["date"] >= val_cutoff].copy().reset_index(drop=True)

    assert train_out["date"].max() < val_out["date"].min(), "LEAKAGE DETECTED: Train overlaps Val!"
    assert val_out["date"].max() < test_out["date"].min(), "LEAKAGE DETECTED: Val overlaps Test!"

    return train_out, val_out, test_out, imputer


def run_pipeline(
    raw_df: pd.DataFrame,
    drop_warmup: bool = True,
    imputer: Optional[TrainingImputer] = None,
) -> pd.DataFrame:
    """
    Runs preprocessing and feature engineering on a single dataframe.
    For train/val/test modeling workflows, use run_leak_free_preprocessing() so
    imputation statistics are fit strictly on the training split only.
    """
    print("1. Handling missing values with causal clinical imputation...")
    df = handle_missing_values(raw_df, imputer=imputer)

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
