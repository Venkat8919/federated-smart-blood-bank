"""
Unit and Integration Tests for Federated Learning (Flower Framework).

Verifies:
1. Physical and logical client dataset isolation.
2. Strict parameter exchange (zero clinical data leakage).
3. Sample-weighted FedAvg aggregation mathematics.
4. Client state-dict parameter serialization and deserialization.
5. Global checkpoint persistence and architecture validity.
"""

import os
import json
import numpy as np
import pandas as pd
import torch
from django.test import TestCase

import flwr as fl
from flwr.common import (
    FitRes,
    Status,
    Code,
    ndarrays_to_parameters,
    parameters_to_ndarrays
)

from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from federated.clients.blood_bank_client import create_client, BloodBankFlowerClient
from federated.clients.privacy_verifier import ParameterPrivacyAuditor
from federated.strategy.weighted_fedavg import WeightedFedAvg
from federated.server.server import FederatedServerCoordinator


class FederatedLearningTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.data_base_dir = "ml/data/federated_clients"
        cls.client_ids = ["BB-METRO-01", "BB-HERITAGE-02", "BB-APEX-03"]

    def test_client_data_isolation(self):
        """
        Verify each client's dataset is physically isolated in separate folders
        and contains ONLY records belonging to that specific blood bank.
        """
        expected_names = {
            "BB-METRO-01": "Metro Central Blood Bank",
            "BB-HERITAGE-02": "Heritage Regional Blood Bank",
            "BB-APEX-03": "Apex Regional Transfusion Center"
        }

        for client_id in self.client_ids:
            client_dir = os.path.join(self.data_base_dir, client_id)
            self.assertTrue(os.path.exists(client_dir), f"Directory {client_dir} does not exist.")

            train_path = os.path.join(client_dir, "train.csv")
            val_path = os.path.join(client_dir, "val.csv")
            test_path = os.path.join(client_dir, "test.csv")

            for split_path in [train_path, val_path, test_path]:
                self.assertTrue(os.path.exists(split_path), f"Split {split_path} not found.")
                df = pd.read_csv(split_path)
                unique_banks = df["blood_bank_name"].unique()

                # Must contain EXACTLY one bank name matching expected
                self.assertEqual(len(unique_banks), 1)
                self.assertEqual(unique_banks[0], expected_names[client_id])

                # Cross-contamination check: assert no other blood bank is present
                for other_id, other_name in expected_names.items():
                    if other_id != client_id:
                        self.assertNotIn(other_name, unique_banks)

    def test_parameter_payload_purity_zero_raw_records(self):
        """
        Verify that parameters exchanged via Flower contain ONLY floating-point tensors
        and zero clinical records, strings, or tabular data.
        """
        client = create_client(client_id="BB-METRO-01", model_type="lstm")
        params = client.get_parameters()

        audit = ParameterPrivacyAuditor.audit_parameter_payload(params, client_id="BB-METRO-01")
        self.assertEqual(audit["privacy_certification"], "PASSED_ZERO_DATA_LEAKAGE")
        self.assertEqual(audit["raw_clinical_records_count"], 0)
        self.assertEqual(audit["total_tensors"], 14)
        self.assertEqual(audit["total_parameters"], 68775)
        self.assertGreater(audit["total_bytes"], 200000)

    def test_client_parameter_roundtrip(self):
        """
        Verify that setting parameters from NumPy arrays updates model weights
        and get_parameters extracts identical values.
        """
        client = create_client(client_id="BB-HERITAGE-02", model_type="lstm")
        original_params = client.get_parameters()

        # Perturb parameters slightly
        perturbed_params = [p + 0.05 for p in original_params]
        client.set_parameters(perturbed_params)

        retrieved_params = client.get_parameters()
        for p_pert, p_ret in zip(perturbed_params, retrieved_params):
            self.assertTrue(np.allclose(p_pert, p_ret, atol=1e-6))

    def test_weighted_fedavg_mathematical_aggregation(self):
        """
        Verify that WeightedFedAvg computes exact sample-weighted parameter averaging:
        w_global = (n1*w1 + n2*w2) / (n1 + n2)
        """
        strategy = WeightedFedAvg(min_fit_clients=2, min_evaluate_clients=2, min_available_clients=2)

        # Client 1: weight 10.0, 100 samples
        w1 = [np.array([10.0, 10.0], dtype=np.float32)]
        p1 = ndarrays_to_parameters(w1)
        res1 = (None, FitRes(
            status=Status(Code.OK, "Success"),
            parameters=p1,
            num_examples=100,
            metrics={"train_loss": 0.5, "bytes_sent": 100, "bytes_received": 100, "client_id": "c1"}
        ))

        # Client 2: weight 30.0, 300 samples
        w2 = [np.array([30.0, 30.0], dtype=np.float32)]
        p2 = ndarrays_to_parameters(w2)
        res2 = (None, FitRes(
            status=Status(Code.OK, "Success"),
            parameters=p2,
            num_examples=300,
            metrics={"train_loss": 0.2, "bytes_sent": 100, "bytes_received": 100, "client_id": "c2"}
        ))

        # Expected: (10.0 * 100 + 30.0 * 300) / 400 = (1000 + 9000) / 400 = 25.0
        agg_params, metrics = strategy.aggregate_fit(server_round=1, results=[res1, res2], failures=[])
        agg_ndarrays = parameters_to_ndarrays(agg_params)

        self.assertEqual(len(agg_ndarrays), 1)
        self.assertTrue(np.allclose(agg_ndarrays[0], np.array([25.0, 25.0], dtype=np.float32)))

        # Expected weighted train loss: (0.5 * 100 + 0.2 * 300) / 400 = 110 / 400 = 0.275
        self.assertAlmostEqual(metrics["train_loss"], 0.275, places=3)

    def test_global_checkpoint_structure(self):
        """
        Verify that the global model checkpoint is a valid PyTorch state dict
        compatible with DemandLSTM architecture.
        """
        checkpoint_path = "federated/checkpoints/global_fedavg_lstm.pt"
        if not os.path.exists(checkpoint_path):
            self.skipTest(f"Checkpoint {checkpoint_path} not yet generated by full simulation.")

        state_dict = torch.load(checkpoint_path, map_location="cpu")
        model = DemandLSTM(input_dim=62, hidden_dim=64, num_layers=2, output_dim=7)
        model.load_state_dict(state_dict)

        # Forward pass test with dummy sequence
        dummy_input = torch.randn(4, 30, 62)
        out = model(dummy_input)
        self.assertEqual(out.shape, (4, 7))
