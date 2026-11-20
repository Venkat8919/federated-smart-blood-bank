# Machine Learning & Explainability Architecture

**Project Name:** Federated Smart Blood Bank  
**Document Version:** 1.0.0  
**Frameworks:** PyTorch 2.x, XGBoost, SHAP  
**Author:** Senior Software Architect & Technical Lead  

---

## 1. Problem Formulation & Objectives

Blood demand prediction is formulated as a **multivariate, multi-step time-series forecasting problem**.

Let $Y_{t}^{(b, g, c)} \in \mathbb{R}^{+}$ represent the quantity of blood units consumed on day $t$ at blood bank $b \in \{1, \dots, B\}$, for blood group $g \in \{\text{A+}, \text{A-}, \text{B+}, \text{B-}, \text{AB+}, \text{AB-}, \text{O+}, \text{O-}\}$ and component type $c \in \{\text{Whole Blood}, \text{PRBC}, \text{FFP}, \text{Platelets}, \text{Cryo}\}$.

Given historical observations over a lookback window of $L = 30$ days:
$$\mathbf{X}_{t} = \left[ \mathbf{y}_{t-L+1}, \dots, \mathbf{y}_{t}, \mathbf{z}_{t-L+1}, \dots, \mathbf{z}_{t+H} \right]$$
where $\mathbf{z}_\tau$ represents exogenous contextual and calendar features, the model learns a parameterized mapping:
$$f_\theta : \mathbf{X}_t \rightarrow \left[ \hat{y}_{t+1}, \hat{y}_{t+2}, \dots, \hat{y}_{t+H} \right]$$
across three clinical operational horizons:
1. **Short-Term ($H = 7$ days):** Tactical daily allocation, cross-matching reservations, and imminent expiry mitigations.
2. **Medium-Term ($H = 14$ days):** Mobile donation camp scheduling, inter-bank surplus listing, and donor call-ups.
3. **Long-Term ($H = 30$ days):** Strategic buffer management, seasonal epidemic preparation, and procurement.

---

## 2. Feature Engineering Pipeline

### 2.1 Feature Categories & Extraction

```
+---------------------------------------------------------------------------------------------------------+
| MULTIVARIATE FEATURE SPACE                                                                              |
+----------------------+--------------------+-------------------------------------------------------------+
| Feature Category     | Feature Name       | Clinical & Technical Rationale                              |
+----------------------+--------------------+-------------------------------------------------------------+
| Historical Lags      | `lag_1`, `lag_2`,  | Autoregressive signal; captures immediate preceding day     |
|                      | `lag_3`, `lag_7`,  | demand and weekly periodicity (e.g., Saturday vs Sunday).   |
|                      | `lag_14`, `lag_30` |                                                             |
+----------------------+--------------------+-------------------------------------------------------------+
| Rolling Statistics   | `roll_mean_7d`,    | Smooths high-frequency noise and trauma shock spikes;      |
|                      | `roll_std_7d`,     | quantifies short-term demand variance.                      |
|                      | `roll_mean_14d`,   |                                                             |
|                      | `roll_mean_30d`    |                                                             |
+----------------------+--------------------+-------------------------------------------------------------+
| Calendar & Temporal  | `day_of_week_sin`, | Encodes cyclic day-of-week without discontinuity;           |
|                      | `day_of_week_cos`, | reflects reduced elective surgeries on weekends.            |
|                      | `month_sin/cos`,   | Captures annual seasonality.                                |
|                      | `is_weekend`       | Binary indicator for weekend operational shifts.            |
+----------------------+--------------------+-------------------------------------------------------------+
| Exogenous Clinical & | `is_public_holiday`| Reduced voluntary blood donations + spike in highway trauma.|
| Environmental        | `dengue_epidemic_idx`| Seasonal vector-borne surge driving massive platelet need.  |
|                      | `hospital_bed_util`| Active hospital occupancy driving routine transfusions.     |
+----------------------+--------------------+-------------------------------------------------------------+
```

### 2.2 Preprocessing & Scaling
- **Target Variable Normalization:** Time series are scaled using `StandardScaler` (zero mean, unit variance) computed *strictly over the training split* to prevent lookahead data leakage:
  $$y_{\text{scaled}} = \frac{y - \mu_{\text{train}}}{\sigma_{\text{train}} + \epsilon}$$
- **Cyclical Encoding:** Periodic temporal features (day of week $d \in [0, 6]$, month $m \in [1, 12]$) are transformed into orthogonal continuous coordinates:
  $$x_{\sin} = \sin\left(\frac{2\pi \cdot d}{7}\right), \quad x_{\cos} = \cos\left(\frac{2\pi \cdot d}{7}\right)$$

---

## 3. Model Architectures & Comparative Evaluation

### 3.1 Primary Model: Deep LSTM Network (`DemandLSTM`)

Long Short-Term Memory networks are uniquely suited for blood demand due to their gating mechanisms that maintain memory across long lookback windows ($L = 30$) while selectively forgetting transient outliers (e.g., a one-day mass casualty event).

```mermaid
flowchart LR
    Input["Input Tensor\n(Batch, Seq_Len=30, Features=18)"] --> LSTM1["LSTM Layer 1\n(Hidden=64, Dropout=0.2)"]
    LSTM1 --> LSTM2["LSTM Layer 2\n(Hidden=32, Dropout=0.2)"]
    LSTM2 --> LastStep["Take Last Time Step\nVector (Hidden=32)"]
    LastStep --> Dense1["Dense Layer\n(Linear 32 -> 16, ReLU)"]
    Dense1 --> DenseOut["Output Projection\n(Linear 16 -> Horizon H)"]
    DenseOut --> Output["Forecast Tensor\n(Batch, H)"]
```

```python
import torch
import torch.nn as nn

class DemandLSTM(nn.Module):
    def __init__(self, input_dim: int = 18, hidden_dim: int = 64, num_layers: int = 2, output_dim: int = 7, dropout: float = 0.2):
        super().__init__()
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers
        
        self.lstm = nn.LSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0
        )
        self.fc_layers = nn.Sequential(
            nn.Linear(hidden_dim, 32),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(32, output_dim)
        )
        
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x shape: (batch_size, seq_len, input_dim)
        lstm_out, _ = self.lstm(x)
        # Extract representation from terminal time step
        last_hidden = lstm_out[:, -1, :]
        out = self.fc_layers(last_hidden)
        return out
```

### 3.2 Comparison Model 1: Gated Recurrent Unit (`DemandGRU`)
- **Structure:** 2-layer GRU with 48 hidden units, followed by linear projection layers.
- **Hypothesis:** Fewer parameters than LSTM (no separate cell state), resulting in faster convergence and lower communication payload during federated learning aggregation on resource-constrained nodes.

### 3.3 Comparison Model 2: Gradient Boosted Trees (`XGBoostRegressor`)
- **Structure:** Multi-output XGBoost Regressor trained on flattened lag and statistical features.
- **Parameters:** `max_depth=5`, `learning_rate=0.05`, `n_estimators=300`, `subsample=0.8`.
- **Role:** High-performance tabular baseline against which deep sequential neural representations are benchmarked.

### 3.4 Loss Function: Huber Loss (Smooth L1)
To protect model weights against gradient explosion caused by extreme mass-casualty demand spikes while retaining strict penalties for routine inaccuracies:
$$L_\delta(y, \hat{y}) = \begin{cases} 
\frac{1}{2}(y - \hat{y})^2 & \text{for } |y - \hat{y}| \le \delta \\
\delta \cdot \left(|y - \hat{y}| - \frac{1}{2}\delta\right) & \text{otherwise}
\end{cases}$$
where $\delta = 1.0$.

### 3.5 Evaluation Metrics
1. **Mean Absolute Error (MAE):** Direct interpretability in terms of blood unit bags.
   $$\text{MAE} = \frac{1}{N} \sum_{i=1}^N |y_i - \hat{y}_i|$$
2. **Root Mean Squared Error (RMSE):** Penalizes large forecast misses heavily.
   $$\text{RMSE} = \sqrt{\frac{1}{N} \sum_{i=1}^N (y_i - \hat{y}_i)^2}$$
3. **Mean Absolute Percentage Error (MAPE):**
   $$\text{MAPE} = \frac{100\%}{N} \sum_{i=1}^N \left| \frac{y_i - \hat{y}_i}{y_i + \epsilon} \right|$$

---

## 4. Explainable AI (XAI) with SHAP

### 4.1 Game-Theoretic Explanation Methodology
To achieve clinical acceptance, black-box predictions must be explainable. We implement **SHAP (SHapley Additive exPlanations)**, derived from cooperative game theory.

The Shapley value $\phi_i$ assigns a payout to feature $i$ representing its marginal contribution to the prediction across all possible feature coalitions $S \subseteq F \setminus \{i\}$:
$$\phi_i(x) = \sum_{S \subseteq F \setminus \{i\}} \frac{|S|!(|F| - |S| - 1)!}{|F|!} \left[ f(S \cup \{i\}) - f(S) \right]$$

### 4.2 Explainer Implementations
1. **For PyTorch LSTM/GRU:** `shap.GradientExplainer` or `shap.DeepExplainer`. We utilize a background dataset of 100 historical demand sequences to compute expected reference values $\mathbb{E}[f(x)]$.
2. **For XGBoost:** `shap.TreeExplainer`, providing exact polynomial-time Shapley attributions.

### 4.3 Structured JSON Schema for Frontend Visualization
The backend serializes SHAP attributions into a structured JSON payload consumed directly by Recharts waterfall widgets on the React dashboard:

```json
{
  "forecast_id": "8f3b14a2-9e8c-4a3d-a51b-7890abcdef12",
  "blood_bank_id": "b1a2c3d4-e5f6-7a8b-9c0d-1e2f3a4b5c6d",
  "target_date": "2026-11-25",
  "blood_group": "B_POSITIVE",
  "component": "PLATELET_CONCENTRATE",
  "predicted_units": 24.5,
  "base_units": 15.0,
  "attributions": [
    {
      "feature": "dengue_epidemic_idx",
      "display_name": "Seasonal Dengue Outbreak Index",
      "contribution_units": +5.8,
      "direction": "INCREASE",
      "clinical_explanation": "Regional viral epidemic status correlates with high platelet consumption."
    },
    {
      "feature": "roll_mean_7d",
      "display_name": "7-Day Historical Moving Average",
      "contribution_units": +2.4,
      "direction": "INCREASE",
      "clinical_explanation": "Recent consumption pace is elevated above historical baseline."
    },
    {
      "feature": "is_weekend",
      "display_name": "Weekend Elective Surgery Reduction",
      "contribution_units": -1.2,
      "direction": "DECREASE",
      "clinical_explanation": "Scheduled elective surgeries drop over Saturday and Sunday."
    },
    {
      "feature": "is_public_holiday",
      "display_name": "Approaching National Holiday",
      "contribution_units": +2.5,
      "direction": "INCREASE",
      "clinical_explanation": "Holiday highway transit correlates with elevated trauma cases."
    }
  ],
  "narrative": "Predicted platelet demand is 24.5 units (+9.5 units above average). The primary driver is the elevated seasonal dengue outbreak index (+5.8 units), followed by holiday trauma risks (+2.5 units)."
}
```

---

## 5. Django Integration & Serving Architecture

```
[Celery Beat Scheduler (Midnight)]
              │
              ▼
    [Extract Local Data] ──► Query local PostgreSQL daily consumption
              │
              ▼
   [Prepare Tensor Batch] ──► Scale features with persisted standardizer
              │
              ▼
    [PyTorch LSTM Inference] ──► Predict 7/14/30-day forecast vectors
              │
              ▼
    [SHAP Explainer Run]  ──► Compute feature attributions
              │
              ▼
    [Persist to PostgreSQL] ──► Save to `DemandForecast` & `SHAPExplanation`
              │
              ▼
    [Safety Threshold Check] ──► If predicted > stock: Trigger Alert
```

- **Cached Model Weights:** PyTorch model instances are instantiated as singletons inside a dedicated service wrapper (`apps.forecasting.services.InferenceService`) to eliminate disk I/O overhead on every REST request.
- **REST Endpoints:**
  - `GET /api/v1/forecasting/demand/?horizon=7&group=O_NEGATIVE`
  - `GET /api/v1/forecasting/explanations/{forecast_id}/`
  - `POST /api/v1/forecasting/evaluate-models/` (generates comparative benchmark metrics)
