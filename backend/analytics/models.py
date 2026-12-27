"""
Analytics Aggregates, Operational Reporting & Metrics
"""

from django.conf import settings
from django.db import models
from common.models import TimeStampedUUIDModel


class InventoryAuditSummary(TimeStampedUUIDModel):
    """
    Daily aggregated summary of stock levels and throughput per blood bank.
    """
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="daily_analytics"
    )
    date = models.DateField(db_index=True)
    total_units_in_stock = models.PositiveIntegerField(default=0)
    units_collected = models.PositiveIntegerField(default=0)
    units_issued = models.PositiveIntegerField(default=0)
    units_expired = models.PositiveIntegerField(default=0)
    units_transferred = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-date"]
        unique_together = ("blood_bank", "date")

    def __str__(self):
        return f"{self.blood_bank.name} on {self.date}: {self.total_units_in_stock} units"


class TransferMetric(TimeStampedUUIDModel):
    """
    Consortium-wide daily inter-bank blood transfer statistics and safety indicators.
    """
    date = models.DateField(unique=True, db_index=True)
    total_transfers_completed = models.PositiveIntegerField(default=0)
    units_moved = models.PositiveIntegerField(default=0)
    average_transit_hours = models.DecimalField(max_digits=4, decimal_places=2, default=0.0)
    cold_chain_breaches_detected = models.PositiveIntegerField(default=0)
    estimated_wastage_prevented_units = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return f"Consortium Metrics for {self.date}: {self.units_moved} units transferred"


# ==============================================================================
# Phase 3: ML, Federated Learning, SHAP & DSS Traceability Persistence Models
# ==============================================================================

class MLModelVersion(TimeStampedUUIDModel):
    """
    Registry of trained forecasting checkpoints and baseline models with checksum
    and dataset provenance for full experimental traceability.
    """
    MODEL_TYPE_CHOICES = [
        ("FEDAVG_LSTM", "Federated LSTM (Flower FedAvg)"),
        ("LSTM", "Centralized LSTM"),
        ("GRU", "Centralized GRU"),
        ("XGBOOST", "Centralized XGBoost"),
        ("LOCAL_LSTM", "Local-Only LSTM"),
        ("BASELINE_MA7", "7-Day Moving Average Baseline"),
        ("BASELINE_NAIVE", "Lag-1 Naive Persistence Baseline"),
    ]
    DATASET_LABEL_CHOICES = [
        ("SYNTHETIC_BENCHMARK", "Synthetic Experimental Benchmark Dataset"),
        ("POSTGRESQL_LIVE", "Live PostgreSQL Operational Records"),
    ]

    name = models.CharField(max_length=120)
    model_type = models.CharField(max_length=32, choices=MODEL_TYPE_CHOICES, db_index=True)
    version_tag = models.CharField(max_length=64, unique=True)
    architecture = models.CharField(max_length=100, default="")
    artifact_path = models.CharField(max_length=255, blank=True, default="")
    artifact_sha256 = models.CharField(max_length=64, blank=True, default="")
    input_dim = models.PositiveIntegerField(default=62)
    output_dim = models.PositiveIntegerField(default=7)
    random_seed = models.IntegerField(null=True, blank=True)
    dataset_label = models.CharField(
        max_length=32,
        choices=DATASET_LABEL_CHOICES,
        default="SYNTHETIC_BENCHMARK"
    )
    hyperparameters = models.JSONField(default=dict, blank=True)
    metrics = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    trained_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.version_tag} ({self.model_type})"


class FederatedExperimentRun(TimeStampedUUIDModel):
    """
    Records a complete Flower federated training experiment (including dropout config,
    communication overhead, dataset provenance, and privacy limitations).
    """
    STATUS_CHOICES = [
        ("RUNNING", "Running"),
        ("COMPLETED", "Completed"),
        ("FAILED", "Failed"),
    ]

    experiment_name = models.CharField(max_length=140, unique=True)
    model_type = models.CharField(max_length=32, default="lstm")
    global_model_version = models.ForeignKey(
        MLModelVersion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="federated_runs"
    )
    num_rounds = models.PositiveIntegerField(default=1)
    local_epochs = models.PositiveIntegerField(default=1)
    learning_rate = models.FloatField(default=1e-3)
    random_seed = models.IntegerField(default=42)
    dropout_enabled = models.BooleanField(default=False)
    total_clients_configured = models.PositiveIntegerField(default=3)
    total_communication_bytes = models.BigIntegerField(default=0)
    raw_dataset_bytes = models.BigIntegerField(default=0)
    total_duration_seconds = models.FloatField(default=0.0)
    final_metrics = models.JSONField(default=dict, blank=True)
    privacy_note = models.TextField(
        default=(
            "Weight-only payload structure audited (zero raw clinical records in tensors). "
            "No formal Differential Privacy (DP-SGD), Secure Aggregation (SecAgg), or gRPC mTLS "
            "is enforced in this experiment."
        )
    )
    execution_mode = models.CharField(max_length=64, default="FLOWER_IN_PROCESS_ORCHESTRATION")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="COMPLETED")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.experiment_name} ({self.model_type}, {self.num_rounds}r)"


class FederatedRoundRecord(TimeStampedUUIDModel):
    """
    Per-round convergence, quorum participation, parameter delta, and bandwidth audit.
    """
    experiment_run = models.ForeignKey(
        FederatedExperimentRun,
        on_delete=models.CASCADE,
        related_name="rounds"
    )
    round_number = models.PositiveIntegerField()
    participating_clients = models.JSONField(default=list)
    dropped_clients = models.JSONField(default=list)
    aggregated_train_loss = models.FloatField(null=True, blank=True)
    fed_val_loss = models.FloatField(null=True, blank=True)
    fed_val_mae = models.FloatField(null=True, blank=True)
    fed_val_rmse = models.FloatField(null=True, blank=True)
    fed_val_wape = models.FloatField(null=True, blank=True)
    global_test_loss = models.FloatField(null=True, blank=True)
    global_test_mae = models.FloatField(null=True, blank=True)
    global_test_rmse = models.FloatField(null=True, blank=True)
    global_test_wape = models.FloatField(null=True, blank=True)
    parameter_delta_l2_norm = models.FloatField(default=0.0)
    global_weights_sha256 = models.CharField(max_length=64, blank=True, default="")
    round_bytes = models.BigIntegerField(default=0)
    cumulative_bytes = models.BigIntegerField(default=0)
    duration_seconds = models.FloatField(default=0.0)

    class Meta:
        ordering = ["experiment_run", "round_number"]
        unique_together = ("experiment_run", "round_number")

    def __str__(self):
        return f"{self.experiment_run.experiment_name} R{self.round_number}"


class FederatedClientParticipation(TimeStampedUUIDModel):
    """
    Per-client per-round participation, training loss, failure reason, and payload audit.
    """
    round_record = models.ForeignKey(
        FederatedRoundRecord,
        on_delete=models.CASCADE,
        related_name="client_records"
    )
    client_id = models.CharField(max_length=64, db_index=True)
    bank_name = models.CharField(max_length=150, blank=True, default="")
    participated = models.BooleanField(default=True)
    failure_reason = models.TextField(blank=True, default="")
    num_examples = models.PositiveIntegerField(default=0)
    train_loss = models.FloatField(null=True, blank=True)
    eval_loss = models.FloatField(null=True, blank=True)
    val_mae = models.FloatField(null=True, blank=True)
    bytes_sent = models.BigIntegerField(default=0)
    bytes_received = models.BigIntegerField(default=0)
    parameter_delta_l2_norm = models.FloatField(default=0.0)
    payload_sha256 = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["round_record", "client_id"]
        unique_together = ("round_record", "client_id")


class ForecastEvaluationMetric(TimeStampedUUIDModel):
    """
    Holdout evaluation metrics linked to an exact MLModelVersion and horizon.
    """
    model_version = models.ForeignKey(
        MLModelVersion,
        on_delete=models.CASCADE,
        related_name="evaluations"
    )
    experiment_run = models.ForeignKey(
        FederatedExperimentRun,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="evaluations"
    )
    horizon_days = models.PositiveIntegerField(default=7)
    eval_split = models.CharField(max_length=40, default="TEST_HOLDOUT")
    mae = models.FloatField()
    rmse = models.FloatField()
    mape_percent = models.FloatField(null=True, blank=True)
    mape_valid_count = models.PositiveIntegerField(default=0)
    wape_percent = models.FloatField()
    r2_score = models.FloatField(null=True, blank=True)
    sample_count = models.PositiveIntegerField(default=0)
    per_step_metrics = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["horizon_days", "mae"]


class DemandForecastRecord(TimeStampedUUIDModel):
    """
    Persisted demand forecast generated by an actual loaded model checkpoint.
    """
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="demand_forecasts"
    )
    model_version = models.ForeignKey(
        MLModelVersion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="forecasts"
    )
    reference_bank_code = models.CharField(max_length=64, db_index=True)
    blood_group = models.CharField(max_length=20)
    component_code = models.CharField(max_length=40)
    horizon_days = models.PositiveIntegerField(default=7)
    reference_date = models.DateField(null=True, blank=True)
    data_source = models.CharField(max_length=48, default="SYNTHETIC_BENCHMARK_SERIES")
    predicted_total_units = models.FloatField()
    mean_daily_demand = models.FloatField(default=0.0)
    surge_risk_detected = models.BooleanField(default=False)
    daily_predictions = models.JSONField(default=list)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="generated_forecasts"
    )

    class Meta:
        ordering = ["-created_at"]


class SHAPExplanationLog(TimeStampedUUIDModel):
    """
    Audit log of SHAP / attribution explanations traced to the underlying model version.
    """
    model_version = models.ForeignKey(
        MLModelVersion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="shap_explanations"
    )
    explainer_type = models.CharField(max_length=48, default="TREE_EXPLAINER")
    blood_bank_ref = models.CharField(max_length=64, db_index=True)
    blood_group = models.CharField(max_length=20)
    component_code = models.CharField(max_length=40)
    horizon_day = models.PositiveIntegerField(default=1)
    base_value = models.FloatField()
    predicted_value = models.FloatField()
    efficiency_axiom_verified = models.BooleanField(default=False)
    efficiency_error = models.FloatField(default=0.0)
    top_features = models.JSONField(default=list)
    scenario_params = models.JSONField(default=dict)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="shap_logs"
    )

    class Meta:
        ordering = ["-created_at"]


class DSSRecommendationRecord(TimeStampedUUIDModel):
    """
    Traceable log of inter-bank transfer recommendations grounded in live stock,
    demand forecasts, biological compatibility, expiry margins, and location rules.
    """
    requesting_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="dss_incoming_recommendations"
    )
    supplying_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.CASCADE,
        related_name="dss_outgoing_recommendations"
    )
    shortage_report = models.ForeignKey(
        "blood_transfers.ShortageReport",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dss_recommendations"
    )
    forecast_record = models.ForeignKey(
        DemandForecastRecord,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dss_recommendations"
    )
    model_version = models.ForeignKey(
        MLModelVersion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dss_recommendations"
    )
    blood_group = models.CharField(max_length=20)
    component_code = models.CharField(max_length=40)
    units_requested = models.PositiveIntegerField(default=1)
    supplying_available_units = models.PositiveIntegerField(default=0)
    supplying_forecast_demand = models.FloatField(default=0.0)
    supplying_shareable_surplus = models.IntegerField(default=0)
    distance_km = models.FloatField(default=0.0)
    estimated_transit_hours = models.FloatField(default=0.0)
    compatibility_type = models.CharField(max_length=32, default="EXACT")
    composite_tfi_score = models.FloatField(default=0.0)
    scores = models.JSONField(default=dict)
    explanation_text = models.TextField(blank=True, default="")
    is_safe_recommended = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at", "-composite_tfi_score"]


# ==============================================================================
# Phase 8: Federated Learning Experiment Management & Process Orchestration
# ==============================================================================

class FederatedExperimentConfig(TimeStampedUUIDModel):
    """
    Stores administrator-configured Flower federated learning experiments and live
    background process execution state (server PID, round progress, logs, outcome).
    """
    AGGREGATION_CHOICES = [
        ("WEIGHTED_FEDAVG", "Weighted FedAvg"),
        ("BONAWITZ_SECAGG", "Weighted FedAvg + Bonawitz Secure Aggregation"),
    ]
    MODEL_CHOICES = [
        ("lstm", "DemandLSTM (Unidirectional 2-Layer)"),
        ("gru", "DemandGRU (2-Layer)"),
    ]
    EXECUTION_STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("STARTING", "Starting"),
        ("RUNNING", "Running"),
        ("STOPPING", "Stopping"),
        ("STOPPED", "Stopped"),
        ("COMPLETED", "Completed"),
        ("FAILED", "Failed"),
        ("INTERRUPTED", "Interrupted"),
    ]

    name = models.CharField(max_length=140, unique=True)
    description = models.TextField(blank=True, default="")
    model_type = models.CharField(max_length=16, choices=MODEL_CHOICES, default="lstm")
    num_rounds = models.PositiveIntegerField(default=2)
    local_epochs = models.PositiveIntegerField(default=1)
    learning_rate = models.FloatField(default=1e-3)
    random_seed = models.IntegerField(default=42)
    selected_banks = models.JSONField(default=list)
    min_clients = models.PositiveIntegerField(default=2)
    aggregation_mode = models.CharField(
        max_length=32, choices=AGGREGATION_CHOICES, default="BONAWITZ_SECAGG"
    )
    secagg_threshold = models.PositiveIntegerField(default=2)
    server_host = models.CharField(max_length=64, default="127.0.0.1")
    server_port = models.PositiveIntegerField(null=True, blank=True)
    round_timeout = models.FloatField(default=120.0)
    resume_from_checkpoint = models.CharField(max_length=255, blank=True, default="")
    extra_params = models.JSONField(default=dict, blank=True)

    status = models.CharField(
        max_length=20, choices=EXECUTION_STATUS_CHOICES, default="DRAFT", db_index=True
    )
    current_round = models.PositiveIntegerField(default=0)
    server_pid = models.IntegerField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True, default="")
    log_dir = models.CharField(max_length=255, blank=True, default="")
    output_dir = models.CharField(max_length=255, blank=True, default="")
    history_json_path = models.CharField(max_length=255, blank=True, default="")
    server_log_path = models.CharField(max_length=255, blank=True, default="")
    live_metrics = models.JSONField(default=dict, blank=True)

    experiment_run = models.ForeignKey(
        FederatedExperimentRun,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="managed_configs",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_fl_experiments",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} [{self.status}] ({self.model_type}, {self.aggregation_mode})"


class FederatedClientProcess(TimeStampedUUIDModel):
    """
    Tracks an independent Flower client OS subprocess belonging to a managed experiment.
    """
    CLIENT_STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("STARTING", "Starting"),
        ("CONNECTED", "Connected"),
        ("TRAINING", "Training"),
        ("COMPLETED", "Completed"),
        ("DISCONNECTED", "Disconnected"),
        ("FAILED", "Failed"),
        ("STOPPED", "Stopped"),
    ]

    experiment = models.ForeignKey(
        FederatedExperimentConfig,
        on_delete=models.CASCADE,
        related_name="client_processes",
    )
    bank_id = models.CharField(max_length=64, db_index=True)
    bank_name = models.CharField(max_length=150, blank=True, default="")
    pid = models.IntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=CLIENT_STATUS_CHOICES, default="PENDING"
    )
    exit_code = models.IntegerField(null=True, blank=True)
    log_path = models.CharField(max_length=255, blank=True, default="")
    last_message = models.CharField(max_length=255, blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["experiment", "bank_id"]
        unique_together = ("experiment", "bank_id")

    def __str__(self):
        return f"{self.experiment.name} / {self.bank_id} [{self.status}]"


class PersonalizedModelRecord(TimeStampedUUIDModel):
    """
    Phase 9: Persisted bank-specific personalized model adapted locally from a
    verified global federated checkpoint (FedAvg or FedProx).
    """
    bank_id = models.CharField(max_length=64, db_index=True)
    model_type = models.CharField(max_length=16, default="lstm")
    global_model_version = models.ForeignKey(
        MLModelVersion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="personalized_children",
    )
    global_checkpoint_sha256 = models.CharField(max_length=64, blank=True, default="")
    personalized_checkpoint_path = models.CharField(max_length=255, blank=True, default="")
    personalized_checkpoint_sha256 = models.CharField(max_length=64, blank=True, default="")
    local_epochs = models.PositiveIntegerField(default=2)
    learning_rate = models.FloatField(default=3e-4)
    rare_group_weight = models.FloatField(default=2.0)
    proximal_mu = models.FloatField(default=0.01)
    global_eval = models.JSONField(default=dict, blank=True)
    personalized_eval = models.JSONField(default=dict, blank=True)
    mae_improvement = models.FloatField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="personalized_fl_models",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Personalized {self.model_type.upper()} / {self.bank_id} (ΔMAE={self.mae_improvement})"


class FederatedBankIdentity(TimeStampedUUIDModel):
    """
    Phase 10: Public-key identity and participation authorization record for a
    federated blood-bank node. NEVER stores private keys.
    """
    CREDENTIAL_STATUS_CHOICES = [
        ("PENDING", "Pending Approval"),
        ("ACTIVE", "Active"),
        ("EXPIRED", "Expired"),
        ("SUSPENDED", "Suspended"),
        ("REVOKED", "Revoked"),
    ]

    federated_bank_id = models.CharField(max_length=64, unique=True, db_index=True)
    bank_name = models.CharField(max_length=160)
    institution_info = models.TextField(blank=True, default="")
    blood_bank = models.ForeignKey(
        "hospitals.BloodBank",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="federated_identities",
    )
    client_identity_cn = models.CharField(max_length=120, blank=True, default="")
    key_algorithm = models.CharField(max_length=32, default="Ed25519")
    public_key_pem = models.TextField()
    key_fingerprint = models.CharField(max_length=64, db_index=True)
    credential_status = models.CharField(
        max_length=20, choices=CREDENTIAL_STATUS_CHOICES, default="PENDING"
    )
    is_approved = models.BooleanField(default=False)
    is_active = models.BooleanField(default=False)
    is_revoked = models.BooleanField(default=False)
    revoked_reason = models.CharField(max_length=255, blank=True, default="")
    allowed_experiments = models.JSONField(default=list, blank=True)
    registered_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_rotated_at = models.DateTimeField(null=True, blank=True)
    last_connected_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["federated_bank_id"]

    def __str__(self):
        return f"{self.federated_bank_id} [{self.credential_status}]"
