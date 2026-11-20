"""
Model Training Engine for Blood Demand Forecasting.

Trains:
1. DemandLSTM (PyTorch) with Huber Loss & Early Stopping.
2. DemandGRU (PyTorch) with Huber Loss & Early Stopping.
3. DemandXGBoost (Multi-Output Gradient Boosted Trees Baseline).

Saves checkpoints, evaluation metrics, and training curves.
"""

import os
import copy
import json
import time
import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.optim.lr_scheduler import ReduceLROnPlateau
import numpy as np

from ml.models.lstm import DemandLSTM
from ml.models.gru import DemandGRU
from ml.models.xgboost_baseline import DemandXGBoost
from ml.evaluation.metrics import evaluate_forecast


def train_pytorch_model(
    model: nn.Module,
    train_loader,
    val_loader,
    target_mean: float,
    target_std: float,
    num_epochs: int = 20,
    lr: float = 1e-3,
    patience: int = 6,
    device: str = "cpu",
    model_name: str = "model"
):
    """
    Trains a PyTorch sequential model (LSTM or GRU) using Huber loss.
    """
    model.to(device)
    criterion = nn.SmoothL1Loss(beta=1.0)
    optimizer = AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = ReduceLROnPlateau(optimizer, mode="min", factor=0.5, patience=2)

    history = {
        "train_loss": [],
        "val_loss": [],
        "val_mae": []
    }

    best_val_loss = float("inf")
    best_weights = None
    patience_counter = 0

    print(f"\nTraining {model_name} on {device.upper()} (Max Epochs: {num_epochs}, Initial LR: {lr})...")
    start_time = time.time()

    for epoch in range(1, num_epochs + 1):
        # 1. Training Phase
        model.train()
        train_loss_total = 0.0

        for X_batch, y_scaled_batch, _ in train_loader:
            X_batch = X_batch.to(device)
            y_scaled_batch = y_scaled_batch.to(device)

            optimizer.zero_grad()
            preds_scaled = model(X_batch)
            loss = criterion(preds_scaled, y_scaled_batch)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()

            train_loss_total += loss.item() * len(X_batch)

        epoch_train_loss = train_loss_total / len(train_loader.dataset)

        # 2. Validation Phase
        model.eval()
        val_loss_total = 0.0
        val_preds_list = []
        val_targets_list = []

        with torch.no_grad():
            for X_batch, y_scaled_batch, y_raw_batch in val_loader:
                X_batch = X_batch.to(device)
                y_scaled_batch = y_scaled_batch.to(device)

                preds_scaled = model(X_batch)
                loss = criterion(preds_scaled, y_scaled_batch)
                val_loss_total += loss.item() * len(X_batch)

                # Convert scaled predictions back to raw blood unit bags
                preds_raw = (preds_scaled.cpu().numpy() * target_std) + target_mean
                val_preds_list.append(preds_raw)
                val_targets_list.append(y_raw_batch.numpy())

        epoch_val_loss = val_loss_total / len(val_loader.dataset)
        val_preds = np.concatenate(val_preds_list, axis=0)
        val_targets = np.concatenate(val_targets_list, axis=0)
        epoch_val_mae = float(np.mean(np.abs(val_targets - np.clip(val_preds, 0, None))))

        scheduler.step(epoch_val_loss)
        current_lr = optimizer.param_groups[0]["lr"]

        history["train_loss"].append(round(epoch_train_loss, 5))
        history["val_loss"].append(round(epoch_val_loss, 5))
        history["val_mae"].append(round(epoch_val_mae, 3))

        print(
            f"Epoch [{epoch:02d}/{num_epochs:02d}] "
            f"Train Loss: {epoch_train_loss:.4f} | "
            f"Val Loss: {epoch_val_loss:.4f} | "
            f"Val MAE: {epoch_val_mae:.2f} units | "
            f"LR: {current_lr:.6f}"
        )

        # Early stopping & model checkpointing
        if epoch_val_loss < best_val_loss:
            best_val_loss = epoch_val_loss
            best_weights = copy.deepcopy(model.state_dict())
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= patience:
                print(f"Early stopping triggered at epoch {epoch} (No improvement for {patience} epochs).")
                break

    train_time = round(time.time() - start_time, 2)
    print(f"Completed {model_name} training in {train_time}s. Best Val Loss: {best_val_loss:.4f}")

    # Restore best checkpoint
    model.load_state_dict(best_weights)
    return model, history, train_time


def predict_pytorch(model: nn.Module, test_loader, target_mean: float, target_std: float, device: str = "cpu"):
    """
    Generates test predictions in raw blood unit scale.
    """
    model.eval()
    all_preds = []
    all_targets = []

    with torch.no_grad():
        for X_batch, _, y_raw_batch in test_loader:
            X_batch = X_batch.to(device)
            preds_scaled = model(X_batch)
            preds_raw = (preds_scaled.cpu().numpy() * target_std) + target_mean
            all_preds.append(preds_raw)
            all_targets.append(y_raw_batch.numpy())

    y_pred = np.clip(np.concatenate(all_preds, axis=0), 0.0, None)
    y_true = np.concatenate(all_targets, axis=0)
    return y_true, y_pred


def train_xgboost(tabular_data: dict):
    """
    Trains multi-output XGBoost baseline on tabular lag features.
    """
    print("\nTraining XGBoost Multi-Output Tabular Baseline...")
    start_time = time.time()

    X_train = tabular_data["X_train"]
    y_train = tabular_data["y_train"]
    X_test = tabular_data["X_test"]
    y_test = tabular_data["y_test"]

    xgb_model = DemandXGBoost(
        n_estimators=150,
        max_depth=5,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8
    )
    xgb_model.fit(X_train, y_train)

    train_time = round(time.time() - start_time, 2)
    print(f"Completed XGBoost training in {train_time}s.")

    y_pred = np.clip(xgb_model.predict(X_test), 0.0, None)
    return xgb_model, y_test, y_pred, train_time
