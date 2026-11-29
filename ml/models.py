"""
Neural Network and Machine Learning Architectures for Event Management System
Department of CSE (AI & ML), KLS VDIT Haliyal

Includes:
1. Deep Neural Network (MLP) for Participant Feedback Sentiment Analysis
2. Neural Recommendation Network for Event-Student Matching
3. Machine Learning / Gradient Boosted Model for Event Turnout & Attendance Prediction
"""

import math
import json
import os

# Base NumPy-based Neural Network Layer implementation for ultra-fast, zero-dependency inference
class DenseLayer:
    def __init__(self, weights, biases, activation="relu"):
        self.weights = weights  # shape: (in_features, out_features)
        self.biases = biases    # shape: (out_features,)
        self.activation = activation

    def forward(self, x):
        # x is 1D or 2D list/array
        out = []
        for j in range(len(self.biases)):
            val = self.biases[j]
            for i in range(len(x)):
                val += x[i] * self.weights[i][j]
            if self.activation == "relu":
                out.append(max(0.0, val))
            elif self.activation == "sigmoid":
                out.append(1.0 / (1.0 + math.exp(-max(-500.0, min(500.0, val)))))
            elif self.activation == "linear":
                out.append(val)
            else:
                out.append(val)
        return out

class MultiLayerPerceptron:
    """Multi-Layer Perceptron Deep Neural Network for inference."""
    def __init__(self, layers):
        self.layers = layers

    def predict_proba(self, x):
        curr = x
        for i, layer in enumerate(self.layers):
            if i == len(self.layers) - 1:
                # Output layer
                raw = layer.forward(curr)
                # Softmax
                max_val = max(raw)
                exp_vals = [math.exp(v - max_val) for v in raw]
                sum_exp = sum(exp_vals)
                return [v / sum_exp for v in exp_vals]
            else:
                curr = layer.forward(curr)
        return curr

    def predict(self, x):
        probs = self.predict_proba(x)
        return probs.index(max(probs))

# PyTorch Architecture definitions (when PyTorch is available)
try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    class PyTorchSentimentNN(nn.Module):
        """Deep Neural Network for Feedback Sentiment Classification."""
        def __init__(self, input_dim=500, hidden_dim1=128, hidden_dim2=64, num_classes=3):
            super().__init__()
            self.fc1 = nn.Linear(input_dim, hidden_dim1)
            self.bn1 = nn.BatchNorm1d(hidden_dim1)
            self.dropout1 = nn.Dropout(0.3)
            self.fc2 = nn.Linear(hidden_dim1, hidden_dim2)
            self.bn2 = nn.BatchNorm1d(hidden_dim2)
            self.dropout2 = nn.Dropout(0.2)
            self.fc3 = nn.Linear(hidden_dim2, num_classes)

        def forward(self, x):
            x = F.relu(self.bn1(self.fc1(x)))
            x = self.dropout1(x)
            x = F.relu(self.bn2(self.fc2(x)))
            x = self.dropout2(x)
            x = self.fc3(x)
            return x

    class PyTorchRecommendationNN(nn.Module):
        """Deep Neural Collaborative Filtering / Matching Network for Event Recommendations."""
        def __init__(self, input_dim=60, hidden_dim1=64, hidden_dim2=32):
            super().__init__()
            self.fc1 = nn.Linear(input_dim, hidden_dim1)
            self.dropout1 = nn.Dropout(0.2)
            self.fc2 = nn.Linear(hidden_dim1, hidden_dim2)
            self.fc3 = nn.Linear(hidden_dim2, 1)

        def forward(self, x):
            x = F.relu(self.fc1(x))
            x = self.dropout1(x)
            x = F.relu(self.fc2(x))
            return torch.sigmoid(self.fc3(x))

    PYTORCH_READY = True
except ImportError:
    PYTORCH_READY = False
