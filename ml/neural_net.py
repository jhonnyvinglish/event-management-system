"""
Production Deep Neural Network & Machine Learning Engine
Department of CSE (AI & ML), KLS VDIT Haliyal

Implements from scratch using vectorized NumPy:
1. Multi-Layer Perceptron (MLP) Neural Network with Dense Layers, ReLU, Softmax, Cross-Entropy Loss & Adam Optimizer
2. TF-IDF Text Feature Extractor with Unigram + Bigram Tokenization
3. Deep Neural Regressor (MSE Loss, Adam) for Event Turnout & Attendance Forecasting
4. Neural Collaborative Recommender for Student Event Personalization
"""

import math
import re
import json
import os
import numpy as np

# =====================================================================
# 1. NEURAL NETWORK LAYERS & OPTIMIZERS
# =====================================================================

class LayerDense:
    def __init__(self, n_inputs, n_neurons):
        # He / Xavier Normal Initialization
        self.weights = np.random.randn(n_inputs, n_neurons) * np.sqrt(2.0 / n_inputs)
        self.biases = np.zeros((1, n_neurons))
        # Adam optimizer cache
        self.m_w = np.zeros_like(self.weights)
        self.v_w = np.zeros_like(self.weights)
        self.m_b = np.zeros_like(self.biases)
        self.v_b = np.zeros_like(self.biases)

    def forward(self, inputs):
        self.inputs = inputs
        self.output = np.dot(inputs, self.weights) + self.biases
        return self.output

    def backward(self, dvalues):
        self.dweights = np.dot(self.inputs.T, dvalues)
        self.dbiases = np.sum(dvalues, axis=0, keepdims=True)
        self.dinputs = np.dot(dvalues, self.weights.T)
        return self.dinputs

class ActivationReLU:
    def forward(self, inputs):
        self.inputs = inputs
        self.output = np.maximum(0, inputs)
        return self.output

    def backward(self, dvalues):
        self.dinputs = dvalues.copy()
        self.dinputs[self.inputs <= 0] = 0
        return self.dinputs

class ActivationSoftmax:
    def forward(self, inputs):
        self.inputs = inputs
        exp_values = np.exp(inputs - np.max(inputs, axis=1, keepdims=True))
        probabilities = exp_values / np.sum(exp_values, axis=1, keepdims=True)
        self.output = probabilities
        return self.output

    def backward(self, dvalues):
        self.dinputs = np.empty_like(dvalues)
        for index, (single_output, single_dvalues) in enumerate(zip(self.output, dvalues)):
            single_output = single_output.reshape(-1, 1)
            jacobian_matrix = np.diagflat(single_output) - np.dot(single_output, single_output.T)
            self.dinputs[index] = np.dot(jacobian_matrix, single_dvalues)
        return self.dinputs

class LossCategoricalCrossentropy:
    def calculate(self, y_pred, y_true):
        samples = len(y_pred)
        y_pred_clipped = np.clip(y_pred, 1e-7, 1 - 1e-7)
        if len(y_true.shape) == 1:
            correct_confidences = y_pred_clipped[range(samples), y_true]
        elif len(y_true.shape) == 2:
            correct_confidences = np.sum(y_pred_clipped * y_true, axis=1)
        negative_log_likelihoods = -np.log(correct_confidences)
        return np.mean(negative_log_likelihoods)

    def backward(self, dvalues, y_true):
        samples = len(dvalues)
        labels = len(dvalues[0])
        if len(y_true.shape) == 1:
            y_true_one_hot = np.eye(labels)[y_true]
        else:
            y_true_one_hot = y_true
        self.dinputs = (-y_true_one_hot / np.clip(dvalues, 1e-7, 1 - 1e-7)) / samples
        return self.dinputs

class SoftmaxLossCombined:
    """Efficient combined Softmax + Categorical Cross-Entropy derivative."""
    def __init__(self):
        self.activation = ActivationSoftmax()
        self.loss = LossCategoricalCrossentropy()

    def forward(self, inputs, y_true):
        self.output = self.activation.forward(inputs)
        return self.loss.calculate(self.output, y_true)

    def backward(self, dvalues, y_true):
        samples = len(dvalues)
        if len(y_true.shape) == 2:
            y_true = np.argmax(y_true, axis=1)
        self.dinputs = dvalues.copy()
        self.dinputs[range(samples), y_true] -= 1
        self.dinputs = self.dinputs / samples
        return self.dinputs

class OptimizerAdam:
    def __init__(self, learning_rate=0.005, beta_1=0.9, beta_2=0.999, epsilon=1e-7):
        self.learning_rate = learning_rate
        self.current_learning_rate = learning_rate
        self.beta_1 = beta_1
        self.beta_2 = beta_2
        self.epsilon = epsilon
        self.iterations = 0

    def pre_update(self):
        self.iterations += 1

    def update_params(self, layer):
        layer.m_w = self.beta_1 * layer.m_w + (1 - self.beta_1) * layer.dweights
        layer.m_b = self.beta_1 * layer.m_b + (1 - self.beta_1) * layer.dbiases
        
        m_w_corrected = layer.m_w / (1 - self.beta_1 ** self.iterations)
        m_b_corrected = layer.m_b / (1 - self.beta_1 ** self.iterations)
        
        layer.v_w = self.beta_2 * layer.v_w + (1 - self.beta_2) * (layer.dweights ** 2)
        layer.v_b = self.beta_2 * layer.v_b + (1 - self.beta_2) * (layer.dbiases ** 2)
        
        v_w_corrected = layer.v_w / (1 - self.beta_2 ** self.iterations)
        v_b_corrected = layer.v_b / (1 - self.beta_2 ** self.iterations)
        
        layer.weights -= self.current_learning_rate * m_w_corrected / (np.sqrt(v_w_corrected) + self.epsilon)
        layer.biases -= self.current_learning_rate * m_b_corrected / (np.sqrt(v_b_corrected) + self.epsilon)

# =====================================================================
# 2. TF-IDF VECTORIZER FOR NATURAL LANGUAGE FEEDBACK
# =====================================================================

class CustomTfidfVectorizer:
    def __init__(self, max_features=300):
        self.max_features = max_features
        self.vocabulary_ = {}
        self.idf_ = {}

    def _tokenize(self, text):
        clean = re.sub(r"[^a-zA-Z0-9\s]", " ", text.lower())
        words = clean.split()
        stopwords = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "is", "was", "were", "it", "by"}
        filtered = [w for w in words if w not in stopwords and len(w) > 2]
        # Generate unigrams + bigrams
        tokens = list(filtered)
        for i in range(len(filtered) - 1):
            tokens.append(f"{filtered[i]}_{filtered[i+1]}")
        return tokens

    def fit(self, raw_documents):
        doc_counts = {}
        total_docs = len(raw_documents)

        for doc in raw_documents:
            tokens = set(self._tokenize(doc))
            for t in tokens:
                doc_counts[t] = doc_counts.get(t, 0) + 1

        # Select top features by document frequency
        sorted_terms = sorted(doc_counts.items(), key=lambda x: x[1], reverse=True)
        top_terms = [t for t, count in sorted_terms[:self.max_features]]
        
        self.vocabulary_ = {term: idx for idx, term in enumerate(top_terms)}
        # Compute smooth IDF: log((1 + N) / (1 + df)) + 1
        for term in top_terms:
            df = doc_counts[term]
            self.idf_[term] = math.log((1 + total_docs) / (1 + df)) + 1.0
        return self

    def transform(self, raw_documents):
        matrix = np.zeros((len(raw_documents), len(self.vocabulary_)), dtype=np.float32)
        for doc_idx, doc in enumerate(raw_documents):
            tokens = self._tokenize(doc)
            tf = {}
            for t in tokens:
                if t in self.vocabulary_:
                    tf[t] = tf.get(t, 0) + 1
            for term, count in tf.items():
                term_idx = self.vocabulary_[term]
                # sublinear tf: 1 + log(tf)
                tf_val = 1.0 + math.log(count)
                matrix[doc_idx, term_idx] = tf_val * self.idf_[term]

            # L2 normalization
            norm = np.linalg.norm(matrix[doc_idx])
            if norm > 0:
                matrix[doc_idx] /= norm
        return matrix

    def to_dict(self):
        return {
            "vocabulary_": self.vocabulary_,
            "idf_": self.idf_,
            "max_features": self.max_features
        }

    @classmethod
    def from_dict(cls, d):
        obj = cls(max_features=d["max_features"])
        obj.vocabulary_ = d["vocabulary_"]
        obj.idf_ = d["idf_"]
        return obj

# =====================================================================
# 3. DEEP NEURAL NETWORK CLASSIFIER (SENTIMENT MLP)
# =====================================================================

class DeepNeuralNetworkClassifier:
    """
    3-Layer Multi-Layer Perceptron (Dense -> ReLU -> Dense -> ReLU -> Dense -> Softmax)
    """
    def __init__(self, input_dim=300, hidden1=96, hidden2=48, num_classes=3):
        self.layer1 = LayerDense(input_dim, hidden1)
        self.activation1 = ActivationReLU()
        self.layer2 = LayerDense(hidden1, hidden2)
        self.activation2 = ActivationReLU()
        self.layer3 = LayerDense(hidden2, num_classes)
        self.loss_activation = SoftmaxLossCombined()
        self.classes_ = ["Negative", "Neutral", "Positive"]

    def forward(self, X):
        a1 = self.layer1.forward(X)
        r1 = self.activation1.forward(a1)
        a2 = self.layer2.forward(r1)
        r2 = self.activation2.forward(a2)
        a3 = self.layer3.forward(r2)
        return a3

    def train(self, X_train, y_train, epochs=40, batch_size=32, lr=0.005):
        optimizer = OptimizerAdam(learning_rate=lr)
        n_samples = len(X_train)

        history = {"loss": [], "accuracy": []}

        for epoch in range(1, epochs + 1):
            indices = np.random.permutation(n_samples)
            X_shuffled = X_train[indices]
            y_shuffled = y_train[indices]

            epoch_loss = 0.0
            correct = 0

            for start in range(0, n_samples, batch_size):
                end = min(start + batch_size, n_samples)
                batch_X = X_shuffled[start:end]
                batch_y = y_shuffled[start:end]

                # Forward pass
                raw_scores = self.forward(batch_X)
                loss = self.loss_activation.forward(raw_scores, batch_y)
                probs = self.loss_activation.output
                
                # Predictions and stats
                preds = np.argmax(probs, axis=1)
                correct += np.sum(preds == batch_y)
                epoch_loss += loss * len(batch_X)

                # Backward pass
                self.loss_activation.backward(probs, batch_y)
                d3 = self.layer3.backward(self.loss_activation.dinputs)
                d2 = self.activation2.backward(d3)
                d2_layer = self.layer2.backward(d2)
                d1 = self.activation1.backward(d2_layer)
                self.layer1.backward(d1)

                # Update weights
                optimizer.pre_update()
                optimizer.update_params(self.layer1)
                optimizer.update_params(self.layer2)
                optimizer.update_params(self.layer3)

            epoch_acc = correct / n_samples
            avg_loss = epoch_loss / n_samples
            history["loss"].append(round(float(avg_loss), 4))
            history["accuracy"].append(round(float(epoch_acc), 4))

        return history

    def predict_proba(self, X):
        raw = self.forward(X)
        self.loss_activation.forward(raw, np.zeros(len(X), dtype=int))
        return self.loss_activation.output

    def predict(self, X):
        probs = self.predict_proba(X)
        return np.argmax(probs, axis=1)

    def save(self, filepath):
        data = {
            "w1": self.layer1.weights.tolist(),
            "b1": self.layer1.biases.tolist(),
            "w2": self.layer2.weights.tolist(),
            "b2": self.layer2.biases.tolist(),
            "w3": self.layer3.weights.tolist(),
            "b3": self.layer3.biases.tolist(),
            "classes": self.classes_
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def load(self, filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.layer1.weights = np.array(data["w1"])
        self.layer1.biases = np.array(data["b1"])
        self.layer2.weights = np.array(data["w2"])
        self.layer2.biases = np.array(data["b2"])
        self.layer3.weights = np.array(data["w3"])
        self.layer3.biases = np.array(data["b3"])
        self.classes_ = data["classes"]

# =====================================================================
# 4. DEEP NEURAL REGRESSOR FOR TURNOUT PREDICTION
# =====================================================================

class DeepNeuralRegressor:
    """
    Multi-Layer Perceptron Neural Regressor trained with MSE Loss & Adam Optimizer
    Input Features (24) -> Dense(48, ReLU) -> Dense(24, ReLU) -> Dense(1, Linear)
    """
    def __init__(self, input_dim=24, hidden1=48, hidden2=24):
        self.layer1 = LayerDense(input_dim, hidden1)
        self.activation1 = ActivationReLU()
        self.layer2 = LayerDense(hidden1, hidden2)
        self.activation2 = ActivationReLU()
        self.layer3 = LayerDense(hidden2, 1)

    def forward(self, X):
        a1 = self.layer1.forward(X)
        r1 = self.activation1.forward(a1)
        a2 = self.layer2.forward(r1)
        r2 = self.activation2.forward(a2)
        out = self.layer3.forward(r2)
        return out

    def train(self, X_train, y_train, epochs=45, batch_size=32, lr=0.003):
        optimizer = OptimizerAdam(learning_rate=lr)
        n_samples = len(X_train)
        y_train = y_train.reshape(-1, 1)

        history = {"loss": []}

        for epoch in range(1, epochs + 1):
            indices = np.random.permutation(n_samples)
            X_shuffled = X_train[indices]
            y_shuffled = y_train[indices]

            epoch_loss = 0.0

            for start in range(0, n_samples, batch_size):
                end = min(start + batch_size, n_samples)
                batch_X = X_shuffled[start:end]
                batch_y = y_shuffled[start:end]

                preds = self.forward(batch_X)
                # Mean Squared Error Loss
                error = preds - batch_y
                loss = np.mean(error ** 2)
                epoch_loss += loss * len(batch_X)

                # Gradient of MSE: 2 * (preds - y) / N
                dvalues = (2.0 * error) / len(batch_X)

                # Backpropagation
                d3 = self.layer3.backward(dvalues)
                d2 = self.activation2.backward(d3)
                d2_layer = self.layer2.backward(d2)
                d1 = self.activation1.backward(d2_layer)
                self.layer1.backward(d1)

                optimizer.pre_update()
                optimizer.update_params(self.layer1)
                optimizer.update_params(self.layer2)
                optimizer.update_params(self.layer3)

            avg_loss = epoch_loss / n_samples
            history["loss"].append(round(float(avg_loss), 6))

        return history

    def predict(self, X):
        raw = self.forward(X)
        # Clip predicted turnout percentage between 0.40 and 0.99
        return np.clip(raw.flatten(), 0.40, 0.99)

    def save(self, filepath):
        data = {
            "w1": self.layer1.weights.tolist(),
            "b1": self.layer1.biases.tolist(),
            "w2": self.layer2.weights.tolist(),
            "b2": self.layer2.biases.tolist(),
            "w3": self.layer3.weights.tolist(),
            "b3": self.layer3.biases.tolist()
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def load(self, filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.layer1.weights = np.array(data["w1"])
        self.layer1.biases = np.array(data["b1"])
        self.layer2.weights = np.array(data["w2"])
        self.layer2.biases = np.array(data["b2"])
        self.layer3.weights = np.array(data["w3"])
        self.layer3.biases = np.array(data["b3"])
