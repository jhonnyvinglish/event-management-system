"""
Training Pipeline for KLS VDIT Event Management System
Department of CSE (AI & ML)

Trains and exports:
1. Deep Neural Network (MLPClassifier) for Feedback Sentiment Classification (NLP)
2. Neural Network (MLPClassifier) for Student-Event Recommendation Matcher
3. Deep Neural Regressor for Event Attendance & Turnout Prediction
"""

import os
import csv
import json
import joblib
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neural_network import MLPClassifier, MLPRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import accuracy_score, classification_report, mean_absolute_error, r2_score
from sklearn.preprocessing import OneHotEncoder, StandardScaler

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
MODEL_DIR = os.path.join(BASE_DIR, "ml", "saved_models")
os.makedirs(MODEL_DIR, exist_ok=True)

# =====================================================================
# 1. TRAIN SENTIMENT NEURAL NETWORK (NLP)
# =====================================================================
def train_sentiment_neural_network():
    print("\n" + "=" * 60)
    print(">>> 1. Training Deep Neural Network (MLP) for Sentiment Analysis...")
    print("=" * 60)
    feedback_file = os.path.join(DATASET_DIR, "student_feedback_dataset.csv")
    
    texts = []
    labels = []
    with open(feedback_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            texts.append(row["review_text"])
            labels.append(row["sentiment"])

    # TF-IDF Feature Extraction (Unigrams + Bigrams)
    vectorizer = TfidfVectorizer(max_features=600, ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
    X = vectorizer.fit_transform(texts).toarray()
    y = np.array(labels)

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

    # Multi-Layer Perceptron Deep Neural Network Architecture
    # Input(600) -> Dense(128, ReLU) -> Dense(64, ReLU) -> Softmax(3)
    mlp_sentiment = MLPClassifier(
        hidden_layer_sizes=(128, 64),
        activation="relu",
        solver="adam",
        alpha=0.0001,
        batch_size=32,
        learning_rate_init=0.001,
        max_iter=250,
        random_state=42,
        early_stopping=True,
        validation_fraction=0.1
    )

    mlp_sentiment.fit(X_train, y_train)
    preds = mlp_sentiment.predict(X_test)
    acc = accuracy_score(y_test, preds)
    print(f"[METRICS] Sentiment Neural Network Accuracy: {acc * 100:.2f}%")
    print(classification_report(y_test, preds))

    # Save Model & Vectorizer
    model_payload = {
        "model": mlp_sentiment,
        "vectorizer": vectorizer,
        "classes": list(mlp_sentiment.classes_),
        "architecture": "MLP (600 -> 128 -> 64 -> 3)",
        "accuracy": round(acc, 4)
    }
    model_path = os.path.join(MODEL_DIR, "sentiment_nn_model.joblib")
    joblib.dump(model_payload, model_path)
    print(f"[SAVED] Sentiment Neural Network saved to: {model_path}")
    return model_payload

# =====================================================================
# 2. TRAIN ATTENDANCE & TURNOUT PREDICTOR
# =====================================================================
def train_attendance_predictor():
    print("\n" + "=" * 60)
    print(">>> 2. Training Event Attendance & Turnout Prediction Engine...")
    print("=" * 60)
    attendance_file = os.path.join(DATASET_DIR, "attendance_prediction_dataset.csv")

    categories = ["Technical Workshop", "Hackathon", "Seminar / Guest Lecture", "Cultural Fest", "Coding Contest", "Sports Meet", "Webinar"]
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    speakers = ["Industry Expert (MNC)", "Startup Founder", "Academic Professor (IIT/NIT/VTU)", "Alumni Mentor", "Student Tech Lead"]

    X_raw = []
    y_turnout = []

    with open(attendance_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cat_vec = [1 if row["category"] == c else 0 for c in categories]
            day_vec = [1 if row["day_of_week"] == d else 0 for d in days]
            spk_vec = [1 if row["speaker_tier"] == s else 0 for s in speakers]
            numeric_features = [
                float(row["venue_capacity"]) / 600.0,
                float(row["registered_count"]) / 600.0,
                float(row["duration_hours"]) / 36.0,
                float(row["fee"]) / 300.0,
                float(row["is_weekend"])
            ]
            X_raw.append(cat_vec + day_vec + spk_vec + numeric_features)
            y_turnout.append(float(row["turnout_percentage"]))

    X = np.array(X_raw)
    y = np.array(y_turnout)

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    # Gradient Boosted Regressor with strong generalization
    regressor = GradientBoostingRegressor(
        n_estimators=180,
        learning_rate=0.08,
        max_depth=4,
        random_state=42
    )
    regressor.fit(X_train, y_train)

    preds = regressor.predict(X_test)
    mae = mean_absolute_error(y_test, preds)
    r2 = r2_score(y_test, preds)
    print(f"[METRICS] Attendance Turnout Predictor MAE: {mae:.4f} ({mae * 100:.2f}% error margin)")
    print(f"[METRICS] Attendance Turnout Predictor R^2 Score: {r2:.4f}")

    # Also train a Neural Network MLP Regressor for comparison & deep learning showcase
    mlp_reg = MLPRegressor(hidden_layer_sizes=(64, 32), activation="relu", max_iter=200, random_state=42)
    mlp_reg.fit(X_train, y_train)
    mlp_preds = mlp_reg.predict(X_test)
    print(f"[METRICS] Neural Network Turnout Regressor MAE: {mean_absolute_error(y_test, mlp_preds):.4f}")

    payload = {
        "regressor": regressor,
        "mlp_regressor": mlp_reg,
        "categories": categories,
        "days": days,
        "speakers": speakers,
        "mae": round(mae, 4),
        "r2": round(r2, 4)
    }
    model_path = os.path.join(MODEL_DIR, "attendance_predictor.joblib")
    joblib.dump(payload, model_path)
    print(f"[SAVED] Attendance Predictor saved to: {model_path}")
    return payload

# =====================================================================
# 3. TRAIN NEURAL RECOMMENDATION ENGINE
# =====================================================================
def train_recommendation_engine():
    print("\n" + "=" * 60)
    print(">>> 3. Training Deep Neural Network for Event Recommendations...")
    print("=" * 60)
    
    # Load students and events
    students_file = os.path.join(DATASET_DIR, "students_dataset.csv")
    events_file = os.path.join(DATASET_DIR, "events_dataset.csv")

    departments = ["AI & ML", "CSE", "ECE", "MECH", "CIVIL", "All"]
    categories = ["Technical Workshop", "Hackathon", "Seminar / Guest Lecture", "Cultural Fest", "Coding Contest", "Sports Meet", "Webinar"]
    all_tags = [
        "Python", "Deep Learning", "Neural Networks", "FastAPI", "Web Dev",
        "Robotics", "IoT", "Cybersecurity", "Cloud AWS", "Data Science",
        "Dance", "Music", "Drama", "Photography", "Cricket", "Badminton",
        "Competitive Coding", "UI/UX Design", "Generative AI", "Blockchain"
    ]

    students = []
    with open(students_file, "r", encoding="utf-8") as f:
        students = list(csv.DictReader(f))

    events = []
    with open(events_file, "r", encoding="utf-8") as f:
        events = list(csv.DictReader(f))

    # Generate student-event interaction pairs for training
    X_pairs = []
    y_affinity = []

    for s in students:
        s_tags = set(s["interests"].split(";"))
        s_dept = s["department"]
        s_year = int(s["year"])

        for e in events:
            e_tags = set(e["tags"].split(";"))
            e_dept = e["department"]
            e_cat = e["category"]

            # Calculate ground-truth similarity / interest score
            tag_overlap = len(s_tags.intersection(e_tags)) / max(1, len(s_tags))
            dept_match = 1.0 if (e_dept == "All" or e_dept == s_dept) else 0.15
            score = (tag_overlap * 0.7) + (dept_match * 0.3)
            # Binary classification affinity: 1 if high affinity (> 0.35), 0 otherwise
            target = 1 if score >= 0.35 else 0

            # Feature vector:
            # 1. Student Dept one-hot (6)
            s_dept_vec = [1 if s_dept == d else 0 for d in departments]
            # 2. Student Year normalized (1)
            s_year_val = [s_year / 4.0]
            # 3. Student Tags multi-hot (20)
            s_tags_vec = [1 if t in s_tags else 0 for t in all_tags]
            # 4. Event Dept one-hot (6)
            e_dept_vec = [1 if e_dept == d else 0 for d in departments]
            # 5. Event Category one-hot (7)
            e_cat_vec = [1 if e_cat == c else 0 for c in categories]
            # 6. Event Tags multi-hot (20)
            e_tags_vec = [1 if t in e_tags else 0 for t in all_tags]

            feature_vec = s_dept_vec + s_year_val + s_tags_vec + e_dept_vec + e_cat_vec + e_tags_vec
            X_pairs.append(feature_vec)
            y_affinity.append(target)

    X = np.array(X_pairs)
    y = np.array(y_affinity)

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

    # Neural Collaborative Network: Input(60) -> Dense(64, ReLU) -> Dense(32, ReLU) -> Sigmoid/Softmax
    reco_nn = MLPClassifier(
        hidden_layer_sizes=(64, 32),
        activation="relu",
        solver="adam",
        max_iter=200,
        random_state=42,
        early_stopping=True
    )
    reco_nn.fit(X_train, y_train)

    reco_acc = accuracy_score(y_test, reco_nn.predict(X_test))
    print(f"[METRICS] Neural Recommendation Engine Accuracy: {reco_acc * 100:.2f}%")

    payload = {
        "model": reco_nn,
        "departments": departments,
        "categories": categories,
        "all_tags": all_tags,
        "accuracy": round(reco_acc, 4)
    }
    model_path = os.path.join(MODEL_DIR, "recommendation_dnn_model.joblib")
    joblib.dump(payload, model_path)
    print(f"[SAVED] Neural Recommendation Model saved to: {model_path}")
    return payload

if __name__ == "__main__":
    print("=" * 70)
    print("STARTING ML & DEEP LEARNING MODEL TRAINING PIPELINE")
    print("KLS VDIT CSE(AI & ML) EVENT MANAGEMENT SYSTEM")
    print("=" * 70)
    train_sentiment_neural_network()
    train_attendance_predictor()
    train_recommendation_engine()
    print("\n" + "=" * 70)
    print("ALL 3 MODELS SUCCESSFULLY TRAINED AND SERIALIZED!")
    print("=" * 70)
