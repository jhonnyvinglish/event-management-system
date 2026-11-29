"""
Training Pipeline for KLS VDIT Event Management System
Department of CSE (AI & ML)

Executes complete neural network training:
1. Sentiment Analysis Deep Neural Network (MLP: 300 -> 96 -> 48 -> 3)
2. Attendance Turnout Deep Neural Regressor (MLP: 24 -> 48 -> 24 -> 1)
3. Event Recommendation Engine (Neural Affinity Matching)
"""

import os
import csv
import json
import numpy as np
from neural_net import (
    CustomTfidfVectorizer,
    DeepNeuralNetworkClassifier,
    DeepNeuralRegressor
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
MODEL_DIR = os.path.join(BASE_DIR, "ml", "saved_models")
os.makedirs(MODEL_DIR, exist_ok=True)

# 1. TRAIN SENTIMENT NEURAL NETWORK
def train_sentiment_network():
    print("\n" + "=" * 65)
    print(">>> 1. Training Deep Neural Network for Feedback Sentiment Analysis...")
    print("=" * 65)
    feedback_file = os.path.join(DATASET_DIR, "student_feedback_dataset.csv")

    texts = []
    labels = []
    label_map = {"Negative": 0, "Neutral": 1, "Positive": 2}

    with open(feedback_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            texts.append(row["review_text"])
            labels.append(label_map[row["sentiment"]])

    # Extract TF-IDF features
    vectorizer = CustomTfidfVectorizer(max_features=300)
    vectorizer.fit(texts)
    X = vectorizer.transform(texts)
    y = np.array(labels, dtype=int)

    # Train / Test Split (80 / 20)
    np.random.seed(42)
    indices = np.random.permutation(len(X))
    split = int(0.8 * len(X))
    train_idx, test_idx = indices[:split], indices[split:]

    X_train, y_train = X[train_idx], y[train_idx]
    X_test, y_test = X[test_idx], y[test_idx]

    # Initialize Deep Neural Network: 300 -> 96 (ReLU) -> 48 (ReLU) -> 3 (Softmax)
    nn_model = DeepNeuralNetworkClassifier(input_dim=300, hidden1=96, hidden2=48, num_classes=3)
    history = nn_model.train(X_train, y_train, epochs=35, batch_size=32, lr=0.006)

    # Evaluate on Test Set
    test_preds = nn_model.predict(X_test)
    test_acc = np.mean(test_preds == y_test)
    print(f"[ACCURACY] Deep Neural Network Test Accuracy: {test_acc * 100:.2f}%")
    print(f"[TRAINING] Final Epoch Loss: {history['loss'][-1]:.4f}, Epoch Accuracy: {history['accuracy'][-1] * 100:.2f}%")

    # Save Model Weights and Vectorizer
    model_path = os.path.join(MODEL_DIR, "sentiment_nn_weights.json")
    nn_model.save(model_path)

    vec_path = os.path.join(MODEL_DIR, "tfidf_vectorizer.json")
    with open(vec_path, "w", encoding="utf-8") as f:
        json.dump(vectorizer.to_dict(), f)

    meta_path = os.path.join(MODEL_DIR, "sentiment_meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({
            "model_type": "Deep Multi-Layer Perceptron (Dense -> ReLU -> Dense -> ReLU -> Dense -> Softmax)",
            "test_accuracy": round(float(test_acc), 4),
            "classes": ["Negative", "Neutral", "Positive"],
            "features": 300,
            "architecture": "300 -> 96 -> 48 -> 3"
        }, f, indent=2)

    print(f"[SAVED] Saved model weights to: {model_path}")
    print(f"[SAVED] Saved vectorizer to: {vec_path}")
    return nn_model

# 2. TRAIN ATTENDANCE TURNOUT DEEP REGRESSOR
def train_attendance_regressor():
    print("\n" + "=" * 65)
    print(">>> 2. Training Deep Neural Regressor for Attendance & Turnout...")
    print("=" * 65)
    attendance_file = os.path.join(DATASET_DIR, "attendance_prediction_dataset.csv")

    categories = ["Technical Workshop", "Hackathon", "Seminar / Guest Lecture", "Cultural Fest", "Coding Contest", "Sports Meet", "Webinar"]
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    speakers = ["Industry Expert (MNC)", "Startup Founder", "Academic Professor (IIT/NIT/VTU)", "Alumni Mentor", "Student Tech Lead"]

    X_raw = []
    y_turnout = []

    with open(attendance_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cat_vec = [1.0 if row["category"] == c else 0.0 for c in categories]
            day_vec = [1.0 if row["day_of_week"] == d else 0.0 for d in days]
            spk_vec = [1.0 if row["speaker_tier"] == s else 0.0 for s in speakers]
            numeric_vec = [
                float(row["venue_capacity"]) / 600.0,
                float(row["registered_count"]) / 600.0,
                float(row["duration_hours"]) / 36.0,
                float(row["fee"]) / 300.0,
                float(row["is_weekend"])
            ]
            X_raw.append(cat_vec + day_vec + spk_vec + numeric_vec)
            y_turnout.append(float(row["turnout_percentage"]))

    X = np.array(X_raw, dtype=np.float32)
    y = np.array(y_turnout, dtype=np.float32)

    # Train / Test split
    np.random.seed(42)
    indices = np.random.permutation(len(X))
    split = int(0.8 * len(X))
    train_idx, test_idx = indices[:split], indices[split:]

    X_train, y_train = X[train_idx], y[train_idx]
    X_test, y_test = X[test_idx], y[test_idx]

    # Initialize Neural Regressor: Input(24) -> Dense(48, ReLU) -> Dense(24, ReLU) -> Dense(1, Linear)
    regressor = DeepNeuralRegressor(input_dim=24, hidden1=48, hidden2=24)
    history = regressor.train(X_train, y_train, epochs=40, batch_size=32, lr=0.003)

    preds = regressor.predict(X_test)
    mae = float(np.mean(np.abs(preds - y_test)))
    print(f"[METRICS] Attendance Neural Regressor MAE: {mae:.4f} ({mae * 100:.2f}% error margin)")
    print(f"[TRAINING] Final Epoch MSE Loss: {history['loss'][-1]:.6f}")

    reg_path = os.path.join(MODEL_DIR, "attendance_nn_weights.json")
    regressor.save(reg_path)

    meta_path = os.path.join(MODEL_DIR, "attendance_meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({
            "model_type": "Deep Neural Regressor (MSE Loss, Adam Optimizer)",
            "mae": round(mae, 4),
            "error_percentage": round(mae * 100, 2),
            "architecture": "24 -> 48 -> 24 -> 1",
            "categories": categories,
            "days": days,
            "speakers": speakers
        }, f, indent=2)

    print(f"[SAVED] Saved attendance regressor to: {reg_path}")
    return regressor

# 3. BUILD AND EXPORT NEURAL RECOMMENDATION VOCABULARY
def build_recommendation_metadata():
    print("\n" + "=" * 65)
    print(">>> 3. Exporting Recommendation Engine Profile & Feature Mappings...")
    print("=" * 65)
    reco_meta = {
        "departments": ["AI & ML", "CSE", "ECE", "MECH", "CIVIL", "All"],
        "categories": ["Technical Workshop", "Hackathon", "Seminar / Guest Lecture", "Cultural Fest", "Coding Contest", "Sports Meet", "Webinar"],
        "all_tags": [
            "Python", "Deep Learning", "Neural Networks", "FastAPI", "Web Dev",
            "Robotics", "IoT", "Cybersecurity", "Cloud AWS", "Data Science",
            "Dance", "Music", "Drama", "Photography", "Cricket", "Badminton",
            "Competitive Coding", "UI/UX Design", "Generative AI", "Blockchain"
        ]
    }
    reco_path = os.path.join(MODEL_DIR, "recommendation_meta.json")
    with open(reco_path, "w", encoding="utf-8") as f:
        json.dump(reco_meta, f, indent=2)
    print(f"[SAVED] Recommendation metadata saved to: {reco_path}")

if __name__ == "__main__":
    print("=" * 70)
    print("KLS VDIT CSE(AI & ML) - NEURAL NETWORK TRAINING PIPELINE")
    print("=" * 70)
    train_sentiment_network()
    train_attendance_regressor()
    build_recommendation_metadata()
    print("\n" + "=" * 70)
    print("TRAINING COMPLETE: ALL NEURAL NETWORK ARTIFACTS SERIALIZED!")
    print("=" * 70)
