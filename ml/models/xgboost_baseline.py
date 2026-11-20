"""
Gradient Boosted Trees (XGBoost) Tabular Baseline Model.

Wraps multi-output XGBoost Regressors for multi-step horizon demand forecasting.
Serves as the high-performance tabular benchmark against deep sequential models.
"""

import os
import joblib
import numpy as np
import xgboost as xgb
from sklearn.multioutput import MultiOutputRegressor


class DemandXGBoost:
    def __init__(
        self,
        n_estimators: int = 150,
        max_depth: int = 5,
        learning_rate: float = 0.05,
        subsample: float = 0.8,
        colsample_bytree: float = 0.8,
        random_state: int = 42
    ):
        self.params = {
            "n_estimators": n_estimators,
            "max_depth": max_depth,
            "learning_rate": learning_rate,
            "subsample": subsample,
            "colsample_bytree": colsample_bytree,
            "random_state": random_state,
            "tree_method": "hist",
            "n_jobs": -1
        }
        self.base_regressor = xgb.XGBRegressor(**self.params)
        self.model = MultiOutputRegressor(self.base_regressor)
        self.is_fitted = False

    def fit(self, X: np.ndarray, y: np.ndarray):
        """
        Fits multi-output regressor on tabular lag features.
        X shape: (N, num_features)
        y shape: (N, horizon)
        """
        self.model.fit(X, y)
        self.is_fitted = True
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        """
        Predicts future horizon demand.
        Returns array of shape (N, horizon)
        """
        if not self.is_fitted:
            raise RuntimeError("DemandXGBoost model is not fitted yet.")
        preds = self.model.predict(X)
        return preds

    def save(self, filepath: str):
        """Saves model checkpoint."""
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        joblib.dump(self.model, filepath)

    def load(self, filepath: str):
        """Loads model checkpoint."""
        self.model = joblib.load(filepath)
        self.is_fitted = True
        return self
