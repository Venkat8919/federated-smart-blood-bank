# Federated Learning System Design: Flower & FedAvg

**Project Name:** Federated Smart Blood Bank  
**Document Version:** 1.0.0  
**Framework:** Flower (`flwr` 1.8+), PyTorch 2.x  
**Author:** Senior Software Architect & Technical Lead  

---

## 1. Clinical Rationale & Privacy Imperatives

In conventional machine learning deployments, data from multiple regional blood banks would be collected and consolidated into a central data lake. In blood banking and transfusion medicine, this centralized paradigm faces insurmountable legal, ethical, and practical roadblocks:

1. **Statutory Health Privacy Laws:** Transfusion logs are inextricably linked to recipient medical records (surgical procedures, trauma incidents, hematology diagnoses) and donor identities. Consolidating records across independent healthcare trusts violates health privacy laws (e.g., HIPAA, GDPR, national digital health frameworks).
2. **Institutional Data Sovereignty:** Hospitals and blood banks regard operational consumption records as confidential institutional data.
3. **Data Heterogeneity (Non-IID Characteristics):** Different blood banks experience distinct consumption distributions:
   - *Trauma Center:* High O-negative and Whole Blood usage driven by un-crossmatched emergency transfusions.
   - *Cancer / Hematology Institute:* Disproportionate consumption of Platelet Concentrates and Cryoprecipitate.
   - *Maternity Hospital:* High demand for O-positive and Rh-negative PRBCs.

**Federated Learning (FL)** resolves these challenges. By decentralizing the training process, the machine learning model travels to the data rather than the data traveling to the model.

---

## 2. Federated Architecture & Topology

```mermaid
sequenceDiagram
    autonumber
    participant CentralServer as Flower FL Central Server (FedAvg)
    participant BankA as Bank Node A (Trauma Center)
    participant BankB as Bank Node B (Oncology Hospital)
    participant BankC as Bank Node C (Regional Center)

    Note over CentralServer: 1. Initialize Global Model W_0<br/>Configure FedAvg & Hyperparameters
    
    CentralServer->>BankA: Broadcast Global Weights W_t
    CentralServer->>BankB: Broadcast Global Weights W_t
    CentralServer->>BankC: Broadcast Global Weights W_t

    Note over BankA: Local Training on Local DB<br/>(E epochs, Huber Loss)
    Note over BankB: Local Training on Local DB<br/>(E epochs, Huber Loss)
    Note over BankC: Local Training on Local DB<br/>(E epochs, Huber Loss)

    BankA->>CentralServer: Send Local Weights W_A^{t+1} & Sample Count n_A
    BankB->>CentralServer: Send Local Weights W_B^{t+1} & Sample Count n_B
    BankC->>CentralServer: Send Local Weights W_C^{t+1} & Sample Count n_C

    Note over CentralServer: Federated Averaging Aggregation:<br/>W_{t+1} = (n_A/N)*W_A + (n_B/N)*W_B + (n_C/N)*W_C<br/>Evaluate Global Validation Loss

    CentralServer->>CentralServer: Save Global Checkpoint W_{t+1}
    CentralServer->>BankA: Broadcast Updated Weights W_{t+1}
    CentralServer->>BankB: Broadcast Updated Weights W_{t+1}
    CentralServer->>BankC: Broadcast Updated Weights W_{t+1}
    Note over BankA, BankC: Update Local Django ML Model Weights
```

---

## 3. Mathematical Foundations: Federated Averaging (FedAvg)

Let $K$ be the number of participating blood bank nodes. Each client bank $k$ possesses a private local time-series dataset $\mathcal{D}_k$ with $n_k = |\mathcal{D}_k|$ training samples. The total consortium sample count is:
$$N = \sum_{k=1}^K n_k$$

### 3.1 The Optimization Objective
The global optimization problem seeks a global weight vector $w \in \mathbb{R}^d$ minimizing the weighted sum of local empirical loss functions:
$$\min_{w \in \mathbb{R}^d} F(w) = \sum_{k=1}^K \frac{n_k}{N} F_k(w)$$
where $F_k(w)$ is the empirical risk over the local time-series samples of blood bank $k$:
$$F_k(w) = \frac{1}{n_k} \sum_{i \in \mathcal{D}_k} \mathcal{L}(f(x_i; w), y_i)$$

### 3.2 Aggregation Step
At federated round $t$:
1. The central coordinator samples a fraction $C$ of available blood bank nodes (or all $K$ nodes).
2. The server broadcasts the current global parameters $w_t$.
3. Each participating client performs $E$ epochs of local mini-batch Stochastic Gradient Descent (SGD) or AdamW, updating weights from $w_t$ to $w_{t+1}^k$.
4. Clients transmit only parameter matrices $w_{t+1}^k$ and sample counts $n_k$ back to the coordinator.
5. The coordinator aggregates parameter updates using FedAvg:
$$w_{t+1} = \sum_{k=1}^K \frac{n_k}{N} w_{t+1}^k$$

### 3.3 Handling Non-IID Drift with FedProx (Fallback)
If empirical testing reveals significant client divergence due to specialized hospital profiles, we activate **FedProx**, which introduces a proximal regularization term to the local optimization objective:
$$\min_{w} h_k(w; w_t) = F_k(w) + \frac{\mu}{2} \|w - w_t\|_2^2$$
where $\mu > 0$ restricts local models from drifting excessively far from the global consensus $w_t$.

---

## 4. Flower Client & Server Implementation Design

### 4.1 Flower Client (`BloodBankFlowerClient`)
Each blood bank runs an instance of `flwr.client.NumPyClient` configured to interface with local Django data:

```python
import flwr as fl
import torch
from collections import OrderedDict
from typing import List, Tuple, Dict
from apps.forecasting.models import DemandLSTM
from apps.forecasting.services.data_loader import get_local_bank_dataloader

class BloodBankFlowerClient(fl.client.NumPyClient):
    def __init__(self, bank_id: str, model: DemandLSTM, device: torch.device):
        self.bank_id = bank_id
        self.model = model.to(device)
        self.device = device
        self.train_loader, self.val_loader, self.num_samples = get_local_bank_dataloader(bank_id)
        self.criterion = torch.nn.SmoothL1Loss()
        self.optimizer = torch.optim.AdamW(self.model.parameters(), lr=1e-3, weight_decay=1e-4)

    def get_parameters(self, config: Dict[str, str]) -> List[np.ndarray]:
        """Extract PyTorch model weights as list of NumPy arrays."""
        return [val.cpu().numpy() for _, val in self.model.state_dict().items()]

    def set_parameters(self, parameters: List[np.ndarray]) -> None:
        """Load aggregated global weights into local PyTorch model."""
        params_dict = zip(self.model.state_dict().keys(), parameters)
        state_dict = OrderedDict({k: torch.tensor(v) for k, v in params_dict})
        self.model.load_state_dict(state_dict, strict=True)

    def fit(self, parameters: List[np.ndarray], config: Dict[str, str]) -> Tuple[List[np.ndarray], int, Dict]:
        """Train local model on private bank data for E epochs."""
        self.set_parameters(parameters)
        epochs = int(config.get("local_epochs", 3))
        self.model.train()
        
        running_loss = 0.0
        for _ in range(epochs):
            for x_batch, y_batch in self.train_loader:
                x_batch, y_batch = x_batch.to(self.device), y_batch.to(self.device)
                self.optimizer.zero_grad()
                outputs = self.model(x_batch)
                loss = self.criterion(outputs, y_batch)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=1.0)
                self.optimizer.step()
                running_loss += loss.item()
                
        avg_loss = running_loss / (epochs * len(self.train_loader))
        return self.get_parameters(config={}), self.num_samples, {"train_loss": avg_loss}

    def evaluate(self, parameters: List[np.ndarray], config: Dict[str, str]) -> Tuple[float, int, Dict]:
        """Evaluate global model on local validation set."""
        self.set_parameters(parameters)
        self.model.eval()
        total_loss, total_mae, count = 0.0, 0.0, 0
        
        with torch.no_grad():
            for x_val, y_val in self.val_loader:
                x_val, y_val = x_val.to(self.device), y_val.to(self.device)
                outputs = self.model(x_val)
                loss = self.criterion(outputs, y_val)
                total_loss += loss.item() * len(y_val)
                total_mae += torch.sum(torch.abs(outputs - y_val)).item()
                count += len(y_val)
                
        eval_loss = total_loss / max(count, 1)
        eval_mae = total_mae / max(count, 1)
        return float(eval_loss), count, {"mae": float(eval_mae)}
```

### 4.2 Central Flower Server Strategy
The central server is configured using Flower's `FedAvg` with custom evaluation aggregation and checkpointing:

```python
import flwr as fl
from typing import List, Tuple, Dict, Optional
from flwr.common import Metrics

def weighted_average_metrics(metrics: List[Tuple[int, Metrics]]) -> Metrics:
    """Aggregate evaluation MAE weighted by client sample counts."""
    total_examples = sum(num_examples for num_examples, _ in metrics)
    weighted_mae = sum(num_examples * float(m["mae"]) for num_examples, m in metrics)
    return {"global_mae": weighted_mae / total_examples}

strategy = fl.server.strategy.FedAvg(
    fraction_fit=1.0,           # Sample 100% of available clients
    min_fit_clients=3,          # Minimum 3 clients required to execute round
    min_available_clients=3,    # Wait for at least 3 registered banks
    evaluate_metrics_aggregation_fn=weighted_average_metrics,
    on_fit_config_fn=lambda rnd: {"local_epochs": 3, "current_round": rnd}
)
```

---

## 5. Integration with Django Core

### 5.1 Django Management Commands
To seamlessly integrate with Django's environment and database connection pool:
1. **Server Command:**
   ```bash
   python manage.py run_fl_server --rounds=10 --port=8080
   ```
   Initializes the Flower server, binds to gRPC port 8080, and creates an `FLSession` record in PostgreSQL.
2. **Client Command:**
   ```bash
   python manage.py run_fl_client --bank-id="b1a2c3d4..." --server="127.0.0.1:8080"
   ```
   Loads local data via Django ORM without PII, initializes `BloodBankFlowerClient`, and participates in training rounds.

### 5.2 Hot-Reloading Updated Global Weights
Upon round completion:
1. The Flower coordinator serializes the updated global model weights to disk (e.g., `models/checkpoints/global_model_v{round}.pt`).
2. An audit record is written to `federated_fltraininground` in PostgreSQL with metrics (`aggregated_loss`, `aggregated_mae`).
3. The Django backend's singleton `InferenceService` detects the updated checkpoint timestamp and reloads model weights into memory. Subsequent demand forecasts immediately reflect the consortium's collaborative knowledge.

---

## 6. Security, Integrity & Privacy Guarantees

```
+---------------------------------------------------------------------------------------------------+
| PRIVACY & INTEGRITY CONTROLS                                                                      |
+-----------------------------------+---------------------------------------------------------------+
| Threat / Vulnerability            | Architectural Defense                                         |
+-----------------------------------+---------------------------------------------------------------+
| Patient / Donor PII Leakage       | Strict zero-PII boundary: Only floating-point tensor matrices |
|                                   | (weights/biases) and sample integers leave client nodes.      |
+-----------------------------------+---------------------------------------------------------------+
| Gradient Inversion Attacks        | Gradients are clipped (`max_norm=1.0`); local batch sizes     |
|                                   | ($B \ge 32$) and multi-epoch updates obscure raw records.     |
+-----------------------------------+---------------------------------------------------------------+
| Malicious Model Poisoning         | Server validates tensor shapes and checks for NaN/Inf values; |
|                                   | updates with aberrant loss spikes are rejected.               |
+-----------------------------------+---------------------------------------------------------------+
| Man-in-the-Middle Eavesdropping   | Flower gRPC channels operate over TLS 1.3 with client certs.  |
+-----------------------------------+---------------------------------------------------------------+
```
