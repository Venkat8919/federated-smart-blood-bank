"""
Multi-Layer LSTM Network for Multi-Step Blood Demand Forecasting.

Architecture (default checkpoints are unidirectional; bidirectional=True is optional):
- 2-layer LSTM with hidden units (64) and recurrent dropout regularization
- Dense MLP projection (hidden -> 32 -> 16 -> output_dim)
- Native trained checkpoint horizon: 7 days (iterative rollout used for 14/30 days)
"""

import torch
import torch.nn as nn


class DemandLSTM(nn.Module):
    def __init__(
        self,
        input_dim: int = 62,
        hidden_dim: int = 64,
        num_layers: int = 2,
        output_dim: int = 7,
        dropout: float = 0.2,
        bidirectional: bool = False
    ):
        super().__init__()
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers
        self.output_dim = output_dim
        self.bidirectional = bidirectional
        self.num_directions = 2 if bidirectional else 1

        self.lstm = nn.LSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
            bidirectional=bidirectional
        )

        lstm_output_dim = hidden_dim * self.num_directions

        self.fc_network = nn.Sequential(
            nn.Linear(lstm_output_dim, 32),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(32, 16),
            nn.ReLU(),
            nn.Linear(16, output_dim)
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Args:
            x: Tensor of shape (batch_size, seq_len, input_dim)
        Returns:
            out: Forecast tensor of shape (batch_size, output_dim)
        """
        # lstm_out: (batch_size, seq_len, hidden_dim * num_directions)
        lstm_out, _ = self.lstm(x)

        # Extract last time-step representation
        last_step = lstm_out[:, -1, :]

        # Project to future forecast horizon
        out = self.fc_network(last_step)
        return out
