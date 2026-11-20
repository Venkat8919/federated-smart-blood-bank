# Federated Smart Blood Bank — Machine Learning Dataset Schema & Specification

**Document Version:** 1.0.0  
**Domain:** Healthcare Time-Series Blood Inventory & Demand Forecasting  
**Classification:** Realistic Synthetic Clinical Dataset  
**Target Variable:** `daily_demand_units` (Quantity of blood units transfused/issued per facility per day)

---

## 1. Executive Summary & Clinical Background

Blood products are perishable biological resources characterized by strict physiological shelf lives, non-substitutable immunological compatibility profiles, and inelastic clinical demand:
- **Packed Red Blood Cells (PRBC):** 35–42 days shelf life ($2^\circ\text{C}$ to $6^\circ\text{C}$).
- **Platelet Concentrates:** 5 days shelf life under constant agitation ($20^\circ\text{C}$ to $24^\circ\text{C}$).
- **Fresh Frozen Plasma (FFP):** 365 days shelf life frozen ($\le -18^\circ\text{C}$).
- **Cryoprecipitate:** 365 days shelf life frozen ($\le -18^\circ\text{C}$).
- **Whole Blood:** 35 days shelf life ($2^\circ\text{C}$ to $6^\circ\text{C}$).

Over-procurement leads to expired discards (biohazardous wastage), while under-procurement causes critical stockouts during trauma surgeries, maternal hemorrhages, and oncological treatments.

This dataset is specifically engineered to model **daily multi-facility blood demand** across diverse clinical tiers and regional epidemic contexts, serving as the foundational training data for centralized models (LSTM, GRU, XGBoost) and decentralized **Flower Federated Learning** nodes.

> [!IMPORTANT]
> **Synthetic Data Disclaimer:**  
> All data records generated within this module are **purely synthetic clinical simulations**. While the statistical distributions, seasonal indices, weekday periodicity, and ABO/Rh prevalence strictly mirror established hematology and transfusion medicine epidemiology (e.g., WHO and Indian Red Cross Society guidelines), **no real patient protected health information (PHI) or proprietary hospital records are included**.

---

## 2. Participating Blood Bank Profiles

The dataset simulates three distinct healthcare institutions to evaluate cross-facility demand variance and federated generalization:

| Facility Identifier | Facility Legal Name | Classification | Baseline Demand Scale | Special Operational Characteristics |
| :--- | :--- | :--- | :--- | :--- |
| `BB-METRO-01` | **Metro Central Blood Bank** | Urban Tier-1 Comprehensive Transfusion Hub | High ($30 - 80$ units/day) | High-volume surgical center; severe weekend drops in scheduled elective procedures; high emergency code-red trauma frequency from highway corridors. |
| `BB-HERITAGE-02`| **Heritage Regional Blood Bank** | Semi-Urban Tier-2 District Blood Center | Moderate ($15 - 40$ units/day) | Steady baseline; high scheduled elective surgery peaks on Tuesdays and Thursdays; strong voluntary donation camp collections. |
| `BB-APEX-03` | **Apex Regional Transfusion Center**| Coastal Transfusion Center | Variable ($10 - 55$ units/day) | Extreme seasonal volatility; severe monsoon surges (July–October) where vector-borne epidemics (Dengue) drive a $+150\%$ to $+250\%$ explosion in platelet demand. |

---

## 3. Raw Feature Dictionary & Data Types

Every observation represents a single **facility–group–component–day** time step.

```
Time Horizon: 2024-01-01 to 2026-11-20 (1,055 days per series)
Granularity: Daily
Series Count: 3 Facilities × 8 Blood Groups × 5 Components = 120 Series
Total Theoretical Observations: 120 × 1,055 = 126,600 Daily Rows
```

### 3.1 Identifiers & Temporal Anchor
| Field Name | Type | Allowed Values / Range | Description & Clinical Purpose |
| :--- | :--- | :--- | :--- |
| `record_id` | String (UUID) | e.g. `d3b07384-...` | Unique identifier for each daily record. |
| `date` | Date (`YYYY-MM-DD`) | `2024-01-01` to `2026-11-20` | Calendar timestamp of the observation. |
| `blood_bank_id` | Categorical String | `BB-METRO-01`, `BB-HERITAGE-02`, `BB-APEX-03` | Participating blood center identifier (federated node partition key). |
| `blood_group` | Categorical String | `O+`, `O-`, `A+`, `A-`, `B+`, `B-`, `AB+`, `AB-` | Patient ABO and Rh factor compatibility group. |
| `blood_component`| Categorical String | `PRBC`, `PLATELETS`, `FFP`, `WHOLE_BLOOD`, `CRYO` | Fractionated biological component. |

### 3.2 Clinical Operational Features
| Field Name | Type | Range | Description & Clinical Purpose |
| :--- | :--- | :--- | :--- |
| `daily_demand_units` | Integer | $[0, 150]$ | **Target variable ($y_t$):** Blood units issued/transfused for patients on this date. |
| `daily_supply_units` | Integer | $[0, 180]$ | Total blood units received into the bank (voluntary camps + walk-ins + inter-bank arrivals). |
| `num_requests` | Integer | $[0, 60]$ | Count of clinical requisitions submitted by affiliated trauma centers and wards. |
| `num_fulfilled_requests`| Integer | $[0, 60]$ | Count of requisitions successfully matched and issued to hospital couriers. |
| `opening_inventory_units`| Integer | $[0, 500]$ | Verified in-stock units physically in refrigeration at 00:00 hours. |
| `quarantine_units` | Integer | $[0, 50]$ | Fractionated units awaiting TTI (HIV, HBV, HCV, Syphilis, Malaria) certification. |
| `available_allocatable_units`| Integer | $[0, 480]$ | Units cleared for immediate crossmatching (`opening_inventory` - `quarantine` - `reserved`). |

### 3.3 Exogenous Hospital & Environmental Signals
| Field Name | Type | Range | Description & Clinical Purpose |
| :--- | :--- | :--- | :--- |
| `hospital_bed_occupancy_rate` | Float | $[0.40, 1.00]$ | Mean bed utilization across affiliated network hospitals. Higher occupancy elevates demand. |
| `scheduled_elective_surgeries` | Integer | $[0, 45]$ | Elective procedures scheduled for that day. Low on weekends; high mid-week. |
| `emergency_code_red_count` | Integer | $[0, 8]$ | Mass casualty / internal hemorrhage emergency codes triggered. |
| `is_mass_casualty_event` | Binary ($0/1$) | $\{0, 1\}$ | Disasters, highway multi-vehicle crashes, or industrial explosions causing acute demand spikes. |
| `dengue_epidemic_index` | Float | $[0.0, 1.0]$ | Regional vector-borne seasonal outbreak severity. Drastically elevates Platelet need. |
| `is_public_holiday` | Binary ($0/1$) | $\{0, 1\}$ | National or regional holiday (decreased elective surgery, elevated highway transit trauma). |
| `day_of_week` | Integer | $[0, 6]$ | Day of week ($0 = \text{Monday}, \dots, 6 = \text{Sunday}$). |
| `month` | Integer | $[1, 12]$ | Calendar month. |
| `season` | Categorical String | `WINTER`, `SUMMER`, `MONSOON`, `POST_MONSOON` | Regional climatic season. |

---

## 4. Feature Engineering & Mathematical Formulations

To empower both deep sequential models (LSTM, GRU) and gradient-boosted decision trees (XGBoost), the raw time-series is expanded with autoregressive lags, rolling statistics, and cyclical coordinates:

### 4.1 Autoregressive Lag Features
Captures autoregressive dependencies while respecting temporal order:
$$\text{lag}_k(t) = y_{t-k}, \quad k \in \{1, 2, 3, 7, 14, 21, 30\}$$
- $\text{lag}_1, \text{lag}_2, \text{lag}_3$: Immediate short-term autocorrelation.
- $\text{lag}_7$: Weekly periodicity (e.g., comparing Monday to previous Monday).
- $\text{lag}_{14}, \text{lag}_{30}$: Fortnightly and monthly replenishment cycle memory.

### 4.2 Rolling Window Statistics
Computed strictly over past historical windows to smooth high-frequency trauma noise:
$$\mu_{W}(t) = \frac{1}{W} \sum_{i=1}^W y_{t-i}, \quad \sigma_{W}(t) = \sqrt{\frac{1}{W} \sum_{i=1}^W \left(y_{t-i} - \mu_W(t)\right)^2}$$
- `roll_mean_7d`, `roll_std_7d`: 7-day trailing moving average and volatility.
- `roll_mean_14d`, `roll_std_14d`: 14-day trailing baseline.
- `roll_mean_30d`, `roll_min_30d`, `roll_max_30d`: 30-day tactical reserve envelope.

### 4.3 Cyclical Trigonometric Transformations
Transforms discontinuous integer calendar values into continuous orthogonal trigonometric coordinates:
$$x_{\text{dow\_sin}} = \sin\left(\frac{2\pi \cdot \text{day\_of\_week}}{7}\right), \quad x_{\text{dow\_cos}} = \cos\left(\frac{2\pi \cdot \text{day\_of\_week}}{7}\right)$$
$$x_{\text{month\_sin}} = \sin\left(\frac{2\pi \cdot (\text{month} - 1)}{12}\right), \quad x_{\text{month\_cos}} = \cos\left(\frac{2\pi \cdot (\text{month} - 1)}{12}\right)$$
$$x_{\text{doy\_sin}} = \sin\left(\frac{2\pi \cdot \text{day\_of\_year}}{365.25}\right), \quad x_{\text{doy\_cos}} = \cos\left(\frac{2\pi \cdot \text{day\_of\_year}}{365.25}\right)$$

### 4.4 Clinical Interaction & Risk Indices
- **Fulfillment Ratio:**
  $$\text{fulfillment\_ratio}_t = \frac{\text{num\_fulfilled\_requests}_t}{\text{num\_requests}_t + 10^{-5}}$$
- **Stockout Vulnerability Index:**
  $$\text{stockout\_vulnerability}_t = \frac{\text{roll\_mean\_7d}_t + 1}{\text{available\_allocatable\_units}_t + 1}$$
- **Supply-Demand Net Gap:**
  $$\text{net\_gap}_{t-1} = \text{lag\_1\_supply}_t - \text{lag\_1\_demand}_t$$
- **Platelet Epidemic Interaction:**
  $$\text{platelet\_dengue\_factor}_t = \text{dengue\_epidemic\_index}_t \times \mathbb{I}(\text{component} = \text{PLATELETS})$$

---

## 5. Chronological Train / Validation / Test Splitting Protocol

> [!CAUTION]
> **Data Leakage Prohibition:**  
> Standard random cross-validation ($k$-fold, random shuffling) is strictly forbidden on time-series datasets. Random shuffling leaks future temporal patterns, autocorrelation, and seasonal epidemic trajectories into the past, artificially inflating evaluation metrics.

We enforce a strict **Chronological Split** based on fixed temporal cutoffs:

```
+--------------------------------------------------------------------------------------------------------+
| CHRONOLOGICAL DATA SPLIT (Total: 1,055 Days, Jan 1, 2024 to Nov 20, 2026)                             |
+--------------------------------------------------+-------------------------+---------------------------+
| TRAINING SET (77.7%)                             | VALIDATION SET (14.5%)  | TEST SET (7.8%)           |
| 2024-01-01 -> 2026-03-31                         | 2026-04-01 -> 2026-08-31| 2026-09-01 -> 2026-11-20  |
| 821 Days                                         | 153 Days                | 81 Days                   |
+--------------------------------------------------+-------------------------+---------------------------+
| Baseline learning, feature scaler fitting,       | Hyperparameter tuning,  | Blind out-of-sample       |
| seasonal parameter identification.               | early stopping check.   | clinical benchmark.       |
+--------------------------------------------------+-------------------------+---------------------------+
```

### Anti-Leakage Guardrails
1. **Scaler Isolation:** Feature scalers (`StandardScaler`) must be fitted **strictly on the Training set**. Parameters ($\mu_{\text{train}}, \sigma_{\text{train}}$) are saved and applied as a pure forward transform onto Validation and Test sets.
2. **Lag Boundary Cauterization:** Rolling statistics and lag features for date $t$ are derived exclusively from timestamps $\tau < t$. No forward windowing is used for input features.
3. **Target Exemption:** The target variable (`daily_demand_units`) for date $t$ is strictly decoupled from the input feature vector $\mathbf{x}_t$.
