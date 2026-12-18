"""
Clinical Natural Language Explanation Engine for Blood Demand Forecasting.

Converts mathematical SHAP (Shapley Additive exPlanations) values into
clear, actionable clinical narratives for blood bank officers, haematologists,
and hospital directors.
"""

from typing import Dict, List, Any


FEATURE_METADATA = {
    # Recent Demand Lags
    "demand_lag_1": {
        "display_name": "Yesterday's Transfusion Demand",
        "category": "Recent Clinical Demand",
        "description": "Direct blood unit consumption over the preceding 24 hours.",
        "pos_text": "elevated recent 24-hour transfusion demand",
        "neg_text": "subdued transfusion activity in the preceding 24 hours"
    },
    "demand_lag_2": {
        "display_name": "48-Hour Historical Demand",
        "category": "Recent Clinical Demand",
        "description": "Transfusion volume recorded 2 days prior.",
        "pos_text": "sustained demand over the past 48 hours",
        "neg_text": "lower demand levels 2 days prior"
    },
    "demand_lag_3": {
        "display_name": "72-Hour Historical Demand",
        "category": "Recent Clinical Demand",
        "description": "Transfusion volume recorded 3 days prior.",
        "pos_text": "strong transfusion volume 3 days ago",
        "neg_text": "low consumption 3 days ago"
    },
    "demand_lag_7": {
        "display_name": "Prior Week Same-Day Demand",
        "category": "Recent Clinical Demand",
        "description": "Transfusion volume on the same day of the prior week.",
        "pos_text": "strong cyclical demand on the same day last week",
        "neg_text": "lower baseline demand on the same day last week"
    },
    "demand_lag_14": {
        "display_name": "Two-Week Historical Lag",
        "category": "Recent Clinical Demand",
        "description": "Demand recorded 14 days prior.",
        "pos_text": "elevated fortnightly demand trend",
        "neg_text": "lower historical demand 14 days ago"
    },
    "demand_lag_21": {
        "display_name": "Three-Week Historical Lag",
        "category": "Recent Clinical Demand",
        "description": "Demand recorded 21 days prior.",
        "pos_text": "high 3-week baseline",
        "neg_text": "low 3-week baseline"
    },
    "demand_lag_30": {
        "display_name": "Monthly Historical Demand Lag",
        "category": "Recent Clinical Demand",
        "description": "Demand recorded 30 days prior.",
        "pos_text": "higher demand recorded one month ago",
        "neg_text": "subdued monthly historical baseline"
    },
    # Rolling Statistics
    "roll_mean_7d": {
        "display_name": "7-Day Rolling Average Demand",
        "category": "Recent Clinical Demand",
        "description": "Moving average consumption over the past week.",
        "pos_text": "a rising 7-day trailing consumption average",
        "neg_text": "a declining 7-day average consumption trend"
    },
    "roll_std_7d": {
        "display_name": "7-Day Demand Volatility",
        "category": "Recent Clinical Demand",
        "description": "Standard deviation of demand over 7 days.",
        "pos_text": "erratic and volatile transfusion orders",
        "neg_text": "steady, predictable daily usage patterns"
    },
    "roll_max_7d": {
        "display_name": "7-Day Peak Consumption",
        "category": "Recent Clinical Demand",
        "description": "Maximum units dispensed in any single day over the past week.",
        "pos_text": "recent peak transfusion surges in the past week",
        "neg_text": "absence of major emergency spikes over the past week"
    },
    "roll_min_7d": {
        "display_name": "7-Day Minimum Baseline",
        "category": "Recent Clinical Demand",
        "description": "Lowest recorded demand in the past 7 days.",
        "pos_text": "elevated baseline minimum daily demand",
        "neg_text": "low troughs in weekly usage"
    },
    "roll_mean_14d": {
        "display_name": "14-Day Moving Average Demand",
        "category": "Recent Clinical Demand",
        "description": "Fortnightly trend in blood unit utilization.",
        "pos_text": "an upward fortnightly utilization trend",
        "neg_text": "a cooling fortnightly demand baseline"
    },
    "roll_mean_30d": {
        "display_name": "30-Day Monthly Demand Trend",
        "category": "Recent Clinical Demand",
        "description": "Monthly moving average utilization.",
        "pos_text": "sustained multi-week high regional utilization",
        "neg_text": "lower overall monthly average demand"
    },
    # Hospital Emergency & Surgical Indicators
    "emergency_code_red_count": {
        "display_name": "Hospital Code Red Emergency Alerts",
        "category": "Hospital Emergency & Surgical Activity",
        "description": "Immediate trauma and life-threatening hemorrhage alerts.",
        "pos_text": "multiple active Code Red emergency trauma alerts",
        "neg_text": "zero or minimal Code Red emergency admissions"
    },
    "scheduled_elective_surgeries": {
        "display_name": "Scheduled Elective Surgeries",
        "category": "Hospital Emergency & Surgical Activity",
        "description": "Planned operations requiring cross-matched blood reserves.",
        "pos_text": "high scheduled surgical operating theater volume",
        "neg_text": "reduced elective surgical schedules"
    },
    "hospital_bed_occupancy_rate": {
        "display_name": "Hospital Inpatient Bed Occupancy",
        "category": "Hospital Emergency & Surgical Activity",
        "description": "Proportion of active hospital beds occupied by patients.",
        "pos_text": "near-capacity hospital inpatient bed occupancy",
        "neg_text": "low inpatient occupancy and ICU bed utilization"
    },
    "is_mass_casualty_event": {
        "display_name": "Mass Casualty Incident Flag",
        "category": "Hospital Emergency & Surgical Activity",
        "description": "Declared disaster, collision, or industrial incident.",
        "pos_text": "an active mass casualty trauma response declaration",
        "neg_text": "normal baseline operations with no disaster events"
    },
    # Seasonal & Epidemic Surges
    "dengue_epidemic_index": {
        "display_name": "Regional Dengue Transmission Index",
        "category": "Seasonal & Epidemic Dynamics",
        "description": "Vector-borne viral epidemic severity tracking thrombocytopenia risk.",
        "pos_text": "surging dengue viral incidence requiring platelet support",
        "neg_text": "negligible dengue and viral transmission activity"
    },
    "platelet_dengue_surge": {
        "display_name": "Platelet-Dengue Interaction Factor",
        "category": "Seasonal & Epidemic Dynamics",
        "description": "Compound risk factor linking dengue outbreaks to platelet exhaustion.",
        "pos_text": "acute clinical demand for apheresis and random donor platelets",
        "neg_text": "baseline normal platelet transfusion demand"
    },
    "season_MONSOON": {
        "display_name": "Monsoon Season Climate Factor",
        "category": "Seasonal & Epidemic Dynamics",
        "description": "Seasonal transmission period for vector-borne diseases.",
        "pos_text": "monsoon seasonal vector transmission conditions",
        "neg_text": "non-monsoon climatic period"
    },
    "season_SUMMER": {
        "display_name": "Summer Season Factor",
        "category": "Seasonal & Epidemic Dynamics",
        "description": "Summer seasonal conditions and holiday trauma trends.",
        "pos_text": "summer trauma and dehydration hospitalization trends",
        "neg_text": "non-summer seasonal baseline"
    },
    "season_WINTER": {
        "display_name": "Winter Season Factor",
        "category": "Seasonal & Epidemic Dynamics",
        "description": "Winter seasonal respiratory and cardiac surgical patterns.",
        "pos_text": "winter elective and cardiovascular surgical intensity",
        "neg_text": "non-winter seasonal baseline"
    },
    "season_POST_MONSOON": {
        "display_name": "Post-Monsoon Season Factor",
        "category": "Seasonal & Epidemic Dynamics",
        "description": "Post-monsoon transition period.",
        "pos_text": "post-monsoon convalescence and recovery trends",
        "neg_text": "non-post-monsoon season"
    },
    # Requests & Supply Balance
    "num_requests": {
        "display_name": "Incoming Hospital Blood Requisitions",
        "category": "Hospital Requisitions & Supply",
        "description": "Total requisition orders submitted by clinical wards.",
        "pos_text": "a heavy influx of clinical requisition orders",
        "neg_text": "a low volume of incoming hospital blood requests"
    },
    "num_fulfilled_requests": {
        "display_name": "Fulfilled Clinical Requisitions",
        "category": "Hospital Requisitions & Supply",
        "description": "Number of requests successfully supplied.",
        "pos_text": "high recent requisition fulfillment pace",
        "neg_text": "subdued requisition fulfillment volume"
    },
    "fulfillment_ratio": {
        "display_name": "Requisition Fulfillment Rate",
        "category": "Hospital Requisitions & Supply",
        "description": "Proportion of requests satisfied without backlogging.",
        "pos_text": "stable order satisfaction",
        "neg_text": "unmet clinical requisition backlogs"
    },
    "daily_supply_units": {
        "display_name": "Daily Donation Inflow (Supply)",
        "category": "Inventory & Supply Dynamics",
        "description": "Fresh blood bags collected from voluntary donor camps.",
        "pos_text": "adequate donor camp collections bolstering stock",
        "neg_text": "sluggish donor turnout restricting replenishment"
    },
    "opening_inventory_units": {
        "display_name": "Starting Morning Inventory",
        "category": "Inventory & Supply Dynamics",
        "description": "Available stock in storage fridges at 08:00 AM.",
        "pos_text": "ample reserve inventory dampening stockout urgency",
        "neg_text": "depleted opening reserve inventory creating restocking pressure"
    },
    "stockout_risk_index": {
        "display_name": "Imminent Stockout Risk Ratio",
        "category": "Inventory & Supply Dynamics",
        "description": "Ratio of trailing demand to allocatable stock.",
        "pos_text": "severe stockout threat compelling urgent inventory replenishment",
        "neg_text": "healthy stock coverage mitigating stockout risk"
    },
    "net_gap_lag1": {
        "display_name": "Prior-Day Supply–Demand Balance (Supply - Demand)",
        "category": "Inventory & Supply Dynamics",
        "description": "Supply minus demand from yesterday (positive = surplus buffer; negative = supply deficit).",
        "pos_text": "a prior-day surplus buffer (supply exceeded demand)",
        "neg_text": "a prior-day supply deficit (demand exceeded supply)"
    },
    # Calendar & Temporal Dynamics
    "is_weekend": {
        "display_name": "Weekend Schedule Shift",
        "category": "Calendar & Operational Patterns",
        "description": "Saturday/Sunday operational schedule shift.",
        "pos_text": "weekend emergency and trauma influx",
        "neg_text": "reduced elective surgery throughput over the weekend"
    },
    "is_public_holiday": {
        "display_name": "Public Holiday Operating Status",
        "category": "Calendar & Operational Patterns",
        "description": "Statutory holiday with curtailed elective theater hours.",
        "pos_text": "holiday trauma admissions",
        "neg_text": "holiday postponement of non-urgent surgical procedures"
    },
    "day_of_week": {
        "display_name": "Day of Week Cyclicality",
        "category": "Calendar & Operational Patterns",
        "description": "Day-to-day rhythm in hospital admissions.",
        "pos_text": "high mid-week surgical throughput day",
        "neg_text": "low admission weekday"
    },
    "month": {
        "display_name": "Annual Monthly Cycle",
        "category": "Calendar & Operational Patterns",
        "description": "Annual calendar seasonal cycle.",
        "pos_text": "high-utilization month of the year",
        "neg_text": "traditionally low-utilization month"
    }
}


class ClinicalShapNarrator:
    """
    Translates mathematical Shapley values into human-interpretable clinical prose.
    """
    @staticmethod
    def get_feature_meta(feature_key: str) -> Dict[str, str]:
        if feature_key in FEATURE_METADATA:
            return FEATURE_METADATA[feature_key]

        # Dynamic parsing for one-hot blood group / component / bank features
        if feature_key.startswith("blood_group_"):
            group = feature_key.replace("blood_group_", "")
            return {
                "display_name": f"Blood Group {group} Baseline",
                "category": "Blood Type Profile",
                "description": f"Population prevalence and surgical compatibility baseline for {group}.",
                "pos_text": f"high universal prevalence and clinical demand for {group}",
                "neg_text": f"lower baseline demand for {group}"
            }
        elif feature_key.startswith("blood_component_"):
            comp = feature_key.replace("blood_component_", "")
            return {
                "display_name": f"Component Type ({comp})",
                "category": "Component Characteristics",
                "description": f"Standard clinical shelf-life and indication for {comp}.",
                "pos_text": f"heavy clinical utilization profile of {comp}",
                "neg_text": f"lower baseline utilization of {comp}"
            }
        elif feature_key.startswith("blood_bank_id_"):
            bank_id = feature_key.replace("blood_bank_id_", "")
            return {
                "display_name": f"Blood Center Profile ({bank_id})",
                "category": "Institutional Capacity",
                "description": f"Institutional catchment size and bed capacity for {bank_id}.",
                "pos_text": f"large hospital network catchment volume for {bank_id}",
                "neg_text": f"smaller catchment footprint for {bank_id}"
            }

        return {
            "display_name": feature_key.replace("_", " ").title(),
            "category": "General Operational Feature",
            "description": f"Mathematical model feature: {feature_key}",
            "pos_text": f"elevated values of {feature_key}",
            "neg_text": f"reduced values of {feature_key}"
        }

    @classmethod
    def generate_narrative(
        cls,
        blood_group: str,
        blood_component: str,
        bank_name: str,
        predicted_value: float,
        base_value: float,
        top_positive_features: List[Dict[str, Any]],
        top_negative_features: List[Dict[str, Any]],
        horizon_day: int = 1
    ) -> Dict[str, Any]:
        """
        Constructs an understandable clinical narrative explaining the forecast.
        """
        net_delta = round(predicted_value - base_value, 2)
        pct_change = round((net_delta / max(base_value, 0.1)) * 100, 1)

        horizon_label = f"Day {horizon_day} (Next 24 Hours)" if horizon_day == 1 else f"Day {horizon_day} (+{horizon_day} Days Ahead)"

        # 1. Executive Summary
        if net_delta > 1.0:
            headline = f"Projected Demand Surge (+{net_delta:.1f} Units Above Regional Baseline)"
            severity = "SURGE"
            summary_paragraph = (
                f"The predictive model forecasts a demand of {predicted_value:.1f} units for "
                f"{blood_group} {blood_component} at {bank_name} for {horizon_label}. "
                f"This represents an elevated requirement of +{net_delta:.1f} units (+{pct_change}%) "
                f"relative to the regional historical baseline of {base_value:.1f} units."
            )
        elif net_delta < -1.0:
            headline = f"Projected Demand Decline ({net_delta:.1f} Units Below Regional Baseline)"
            severity = "DECLINE"
            summary_paragraph = (
                f"The predictive model forecasts a demand of {predicted_value:.1f} units for "
                f"{blood_group} {blood_component} at {bank_name} for {horizon_label}. "
                f"This represents a reduced requirement of {net_delta:.1f} units ({pct_change}%) "
                f"below the regional baseline of {base_value:.1f} units."
            )
        else:
            headline = "Projected Steady Demand (Consistent with Regional Baseline)"
            severity = "STEADY"
            summary_paragraph = (
                f"The predictive model forecasts a demand of {predicted_value:.1f} units for "
                f"{blood_group} {blood_component} at {bank_name} for {horizon_label}, "
                f"which is virtually identical to the historical baseline of {base_value:.1f} units."
            )

        # 2. Key Upward Drivers (Positive SHAP Contributors — pushes predicted demand UP)
        positive_bullet_points = []
        for feat in top_positive_features[:4]:
            meta = cls.get_feature_meta(feat["feature"])
            impact = feat["shap_value"]
            raw_val = feat.get("raw_input_value", feat.get("input_value"))
            if feat["feature"] == "net_gap_lag1" and raw_val is not None:
                state_desc = (
                    f"Prior-day surplus balance ({raw_val:+.2f} units)"
                    if raw_val >= 0
                    else f"Prior-day supply deficit ({raw_val:+.2f} units)"
                )
                expl = f"{state_desc} shifted the model forecast upward by +{impact:.2f} units."
            elif raw_val is not None:
                expl = f"{meta['display_name']} (value {raw_val:.2f}) pushed predicted demand upward by +{impact:.2f} units."
            else:
                expl = f"{meta['pos_text'].capitalize()}, adding +{impact:.2f} units to predicted demand."
            positive_bullet_points.append({
                "factor": meta["display_name"],
                "category": meta["category"],
                "shap_impact": round(impact, 2),
                "raw_input_value": round(float(raw_val), 3) if raw_val is not None else None,
                "explanation": expl
            })

        # 3. Key Downward Dampeners (Negative SHAP Contributors — pushes predicted demand DOWN)
        negative_bullet_points = []
        for feat in top_negative_features[:3]:
            meta = cls.get_feature_meta(feat["feature"])
            impact = feat["shap_value"]
            raw_val = feat.get("raw_input_value", feat.get("input_value"))
            if feat["feature"] == "net_gap_lag1" and raw_val is not None:
                state_desc = (
                    f"Prior-day surplus balance ({raw_val:+.2f} units)"
                    if raw_val >= 0
                    else f"Prior-day supply deficit ({raw_val:+.2f} units)"
                )
                expl = f"{state_desc} shifted the model forecast downward by {abs(impact):.2f} units."
            elif raw_val is not None:
                expl = f"{meta['display_name']} (value {raw_val:.2f}) pulled predicted demand downward by {abs(impact):.2f} units."
            else:
                expl = f"{meta['neg_text'].capitalize()}, reducing projected requirement by {abs(impact):.2f} units."
            negative_bullet_points.append({
                "factor": meta["display_name"],
                "category": meta["category"],
                "shap_impact": round(impact, 2),
                "raw_input_value": round(float(raw_val), 3) if raw_val is not None else None,
                "explanation": expl
            })

        # 4. Clinical Operational Recommendation
        if severity == "SURGE":
            if "PLATELET" in blood_component.upper():
                recommendation = (
                    "Recommendation: Alert local apheresis donor registry immediately due to short 5-day shelf-life. "
                    "Verify active dengue and ICU admissions. If local inventory is below 20 units, initiate an "
                    "inter-bank surplus transfer request from neighboring blood banks."
                )
            elif blood_group in ["O-", "O+", "B+"]:
                recommendation = (
                    "Recommendation: Ensure PRBC cross-match reserves are topped up. Check emergency trauma stock "
                    "and review scheduled elective surgical cross-matching to prevent unfulfilled emergency requisitions."
                )
            else:
                recommendation = (
                    "Recommendation: Monitor stock reserves closely. Confirm donor collection appointments "
                    "scheduled for the upcoming 48 hours."
                )
        elif severity == "DECLINE":
            recommendation = (
                "Recommendation: Low projected consumption. Monitor unit expiration dates to prevent wastage. "
                "Consider listing surplus units on the Inter-Bank Blood Sharing network for regional redistribution."
            )
        else:
            recommendation = (
                "Recommendation: Maintain standard inventory safety stock. Routine replenishment workflow is adequate."
            )

        return {
            "headline": headline,
            "severity": severity,
            "summary": summary_paragraph,
            "horizon_label": horizon_label,
            "predicted_units": round(predicted_value, 2),
            "baseline_units": round(base_value, 2),
            "net_impact_units": net_delta,
            "pct_change_vs_baseline": pct_change,
            "top_upward_drivers": positive_bullet_points,
            "top_downward_dampeners": negative_bullet_points,
            "clinical_recommendation": recommendation
        }
