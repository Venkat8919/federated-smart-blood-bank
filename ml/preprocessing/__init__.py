"""
Data preprocessing, feature engineering, and scaling pipelines for demand time-series.
"""

from .synthetic_generator import generate_synthetic_dataset
from .pipeline import (
    TrainingImputer,
    handle_missing_values,
    engineer_autoregressive_features,
    engineer_temporal_and_clinical_features,
    encode_categorical_features,
    run_leak_free_preprocessing,
    run_pipeline,
)
from .splitter import (
    perform_chronological_split,
    scale_features_anti_leakage,
    save_processed_datasets,
    run_split_and_save,
)

__all__ = [
    "generate_synthetic_dataset",
    "TrainingImputer",
    "handle_missing_values",
    "engineer_autoregressive_features",
    "engineer_temporal_and_clinical_features",
    "encode_categorical_features",
    "run_leak_free_preprocessing",
    "run_pipeline",
    "perform_chronological_split",
    "scale_features_anti_leakage",
    "save_processed_datasets",
    "run_split_and_save",
]
