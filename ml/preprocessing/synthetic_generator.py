"""
Synthetic Blood Demand Dataset Generator.

Generates realistic, multi-facility, multi-component blood demand time-series
incorporating real clinical epidemiology, seasonal vectors (Dengue), day-of-week
surgical patterns, and facility-specific volume scales.

DISCLAIMER:
All generated data is strictly synthetic simulation for machine learning and
federated learning evaluation. No real patient health information (PHI) is used.
"""

import uuid
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

# Constants & Enums
BLOOD_BANKS = {
    "BB-METRO-01": {
        "name": "Metro Central Blood Bank",
        "scale": 1.85,
        "type": "URBAN_TRAUMA_HUB",
        "dengue_sensitivity": 0.8,
        "weekend_elective_drop": 0.35,
        "trauma_probability": 0.018,
    },
    "BB-HERITAGE-02": {
        "name": "Heritage Regional Blood Bank",
        "scale": 1.00,
        "type": "DISTRICT_HOSPITAL",
        "dengue_sensitivity": 0.5,
        "weekend_elective_drop": 0.40,
        "trauma_probability": 0.008,
    },
    "BB-APEX-03": {
        "name": "Apex Regional Transfusion Center",
        "scale": 0.85,
        "type": "COASTAL_REGIONAL",
        "dengue_sensitivity": 2.2,  # Coastal region experiences severe monsoon dengue surges
        "weekend_elective_drop": 0.30,
        "trauma_probability": 0.012,
    },
}

BLOOD_GROUPS = {
    "O+": {"weight": 0.380, "rh_negative": False},
    "B+": {"weight": 0.320, "rh_negative": False},
    "A+": {"weight": 0.200, "rh_negative": False},
    "AB+": {"weight": 0.060, "rh_negative": False},
    "O-": {"weight": 0.022, "rh_negative": True},
    "B-": {"weight": 0.010, "rh_negative": True},
    "A-": {"weight": 0.006, "rh_negative": True},
    "AB-": {"weight": 0.002, "rh_negative": True},
}

BLOOD_COMPONENTS = {
    "PRBC": {"base_share": 0.55, "shelf_life_days": 42},
    "FFP": {"base_share": 0.20, "shelf_life_days": 365},
    "PLATELETS": {"base_share": 0.15, "shelf_life_days": 5},
    "WHOLE_BLOOD": {"base_share": 0.07, "shelf_life_days": 35},
    "CRYO": {"base_share": 0.03, "shelf_life_days": 365},
}

PUBLIC_HOLIDAYS_FIXED = [
    (1, 1),   # New Year
    (1, 26),  # Republic Day
    (5, 1),   # May Day
    (8, 15),  # Independence Day
    (10, 2),  # Gandhi Jayanti
    (11, 1),  # State Day
    (12, 25), # Christmas
]


def get_season(month: int) -> str:
    if month in (12, 1, 2):
        return "WINTER"
    elif month in (3, 4, 5):
        return "SUMMER"
    elif month in (6, 7, 8, 9):
        return "MONSOON"
    else:
        return "POST_MONSOON"


def compute_dengue_epidemic_index(date: datetime, facility_meta: dict) -> float:
    """
    Computes seasonal dengue outbreak severity index [0.0, 1.0].
    Peaks in late monsoon (August - October).
    """
    day_of_year = date.timetuple().tm_yday
    # Peak centered around day 250 (early September), width ~50 days
    peak_day = 250
    dist = abs(day_of_year - peak_day)
    base_index = np.exp(-((dist / 40.0) ** 2))
    # Add yearly variant (e.g. 2024 was moderate, 2025 severe, 2026 moderate)
    year_factor = 1.25 if date.year == 2025 else 0.95
    severity = np.clip(base_index * year_factor, 0.0, 1.0)
    return float(np.round(severity, 3))


def generate_synthetic_dataset(
    start_date: str = "2024-01-01",
    end_date: str = "2026-11-20",
    random_seed: int = 42,
    inject_missingness: bool = True
) -> pd.DataFrame:
    """
    Generates synthetic daily blood demand records across all blood banks,
    blood groups, and fractionated components.
    """
    np.random.seed(random_seed)
    date_range = pd.date_range(start=start_date, end=end_date, freq="D")
    records = []

    print(f"Generating synthetic clinical time-series from {start_date} to {end_date} ({len(date_range)} days)...")

    for bank_id, bank_meta in BLOOD_BANKS.items():
        scale = bank_meta["scale"]
        drop_weekend = bank_meta["weekend_elective_drop"]
        trauma_p = bank_meta["trauma_probability"]

        for comp_name, comp_meta in BLOOD_COMPONENTS.items():
            comp_share = comp_meta["base_share"]

            for group_name, group_meta in BLOOD_GROUPS.items():
                group_weight = group_meta["weight"]
                is_rh_neg = group_meta["rh_negative"]

                # Baseline daily demand parameter for this series
                # e.g., Metro + PRBC + O+ has high baseline; Apex + Cryo + AB- has very low baseline
                base_lambda = max(0.5, 45.0 * scale * comp_share * (group_weight / 0.38))

                # Track rolling inventory state across days for realistic continuity
                current_inventory = int(base_lambda * 14)

                for current_date in date_range:
                    dow = current_date.day_of_week
                    month = current_date.month
                    season = get_season(month)
                    is_weekend = int(dow in (5, 6))
                    is_holiday = int((month, current_date.day) in PUBLIC_HOLIDAYS_FIXED)

                    # Dengue epidemic factor
                    dengue_idx = compute_dengue_epidemic_index(current_date, bank_meta)
                    platelet_boost = 1.0
                    if comp_name == "PLATELETS":
                        platelet_boost = 1.0 + (dengue_idx * bank_meta["dengue_sensitivity"])

                    # Day-of-week elective surgery modifier
                    # Peak surgical days: Tuesday (1), Wednesday (2), Thursday (3)
                    dow_modifiers = [1.05, 1.25, 1.20, 1.15, 0.95, 0.65, 0.60]
                    dow_mod = dow_modifiers[dow]
                    if is_weekend:
                        dow_mod *= (1.0 - drop_weekend)

                    # Hospital bed occupancy (correlated with season and weekday)
                    base_occupancy = 0.82 if season == "MONSOON" else 0.76
                    occupancy_noise = np.random.normal(0, 0.04)
                    bed_occupancy = np.clip(base_occupancy + occupancy_noise - (0.05 if is_weekend else 0.0), 0.45, 0.98)

                    # Elective surgery count
                    base_surgeries = int(28 * scale * (dow_mod / 1.1))
                    scheduled_surgeries = max(0, int(np.random.poisson(max(1, base_surgeries))))
                    if is_weekend or is_holiday:
                        scheduled_surgeries = max(0, int(scheduled_surgeries * 0.2))

                    # Emergency trauma / mass casualty event
                    is_mass_casualty = int(np.random.random() < trauma_p)
                    emergency_codes = 0
                    if is_mass_casualty:
                        emergency_codes = np.random.randint(3, 7)
                    elif np.random.random() < 0.15:
                        emergency_codes = np.random.randint(1, 3)

                    # Compute expected demand lambda
                    effective_lambda = base_lambda * dow_mod * platelet_boost * (bed_occupancy / 0.78)
                    if is_mass_casualty:
                        # Massive trauma internal bleeding requires urgent PRBC & Whole Blood
                        trauma_multiplier = 2.8 if comp_name in ("PRBC", "WHOLE_BLOOD") else 1.5
                        effective_lambda *= trauma_multiplier

                    # Sample actual demand units from Poisson / Negative Binomial
                    demand_units = int(np.random.poisson(effective_lambda))
                    # Ensure positive integer
                    demand_units = max(0, demand_units)

                    # Requests submitted by hospitals
                    num_requests = max(1 if demand_units > 0 else 0, int(np.ceil(demand_units / np.random.uniform(1.8, 3.2))))
                    # Fulfilled requests depend on inventory
                    fulfillment_rate = 1.0 if current_inventory >= demand_units else (current_inventory / (demand_units + 1e-4))
                    fulfilled_requests = int(np.clip(round(num_requests * fulfillment_rate), 0, num_requests))

                    # Supply generated (donations + routine intakes)
                    supply_lambda = base_lambda * (1.2 if dow == 6 else 0.95)  # Sunday donation camps
                    daily_supply = int(np.random.poisson(supply_lambda))

                    # Update inventory balance for next day
                    opening_inventory = current_inventory
                    quarantine = max(0, int(daily_supply * 0.3))
                    available_allocatable = max(0, opening_inventory - quarantine)

                    # Next day inventory
                    current_inventory = max(0, opening_inventory + daily_supply - demand_units)

                    records.append({
                        "record_id": str(uuid.uuid4()),
                        "date": current_date.strftime("%Y-%m-%d"),
                        "blood_bank_id": bank_id,
                        "blood_bank_name": bank_meta["name"],
                        "blood_group": group_name,
                        "blood_component": comp_name,
                        "daily_demand_units": demand_units,
                        "daily_supply_units": daily_supply,
                        "num_requests": num_requests,
                        "num_fulfilled_requests": fulfilled_requests,
                        "opening_inventory_units": opening_inventory,
                        "quarantine_units": quarantine,
                        "available_allocatable_units": available_allocatable,
                        "hospital_bed_occupancy_rate": round(bed_occupancy, 4),
                        "scheduled_elective_surgeries": scheduled_surgeries,
                        "emergency_code_red_count": emergency_codes,
                        "is_mass_casualty_event": is_mass_casualty,
                        "dengue_epidemic_index": dengue_idx,
                        "is_public_holiday": is_holiday,
                        "day_of_week": dow,
                        "month": month,
                        "season": season,
                        "is_synthetic": True,
                    })

    df = pd.DataFrame(records)

    # Inject realistic intermittent missing values to test preprocessing pipeline
    if inject_missingness:
        print("Injecting realistic sensor and reporting dropouts (1-2% missingness)...")
        # 1.5% missing in hospital_bed_occupancy_rate
        mask_occ = np.random.random(len(df)) < 0.015
        df.loc[mask_occ, "hospital_bed_occupancy_rate"] = np.nan

        # 1.0% missing in daily_supply_units (phlebotomy reporting delay)
        mask_sup = np.random.random(len(df)) < 0.010
        df.loc[mask_sup, "daily_supply_units"] = np.nan

    print(f"Generated {len(df):,} synthetic records across {df['blood_bank_id'].nunique()} blood banks.")
    return df


if __name__ == "__main__":
    df = generate_synthetic_dataset()
    output_path = "ml/data/raw/blood_demand_raw_synthetic.csv"
    df.to_csv(output_path, index=False)
    print(f"Saved raw synthetic dataset to: {output_path}")
