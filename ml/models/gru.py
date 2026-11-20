"""
Gated Recurrent Unit (GRU) for Multi-Step Blood Demand Forecasting.

Architecture:
- 2-layer GRU with hidden units (48)
- Recurrent dropout
- Linear output projection for configurable horizon H
- Lighter parameter footprint for resource-constrained edge FL nodes
"""

import torch
import torch.nn as nn


class DemandGRU(nn.Module):
    def __init__(
        self,
        input_dim: int = 62,
        hidden_dim: int = 48,
        num_layers: int = 2,
        output_dim: int = 7,
        dropout: float = 0.2
    ):
        super().__init__()
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers
        self.output_dim = output_dim

        self.gru = nn.GRU(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0
        )

        self.fc_network = nn.Sequential(
            nn.Linear(hidden_dim, 24),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(24, output_dim)
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Args:
            x: Tensor of shape (batch_size, seq_len, input_dim)
        Returns:
            out: Forecast tensor of shape (batch_size, output_dim)
        """
        gru_out, _ = self.gru(x)
        last_step = gru_out[:, -1, :]
        out = self.fc_network(last_step)
        return out
