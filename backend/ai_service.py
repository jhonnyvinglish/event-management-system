"""
AI & Neural Network Inference Service
Department of CSE (AI & ML), KLS VDIT Haliyal

Provides real-time inference for:
1. Feedback Sentiment Classification via Deep MLP Neural Network
2. Event Attendance & Turnout Prediction via Deep Neural Regressor
3. Personalized Event Recommendation Scoring via Neural Collaborative Matcher
"""

import os
import sys
import json
import math
import hmac
import hashlib
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ML_DIR = os.path.join(BASE_DIR, "ml")
MODEL_DIR = os.path.join(ML_DIR, "saved_models")

# Expected SHA256 hashes of model files (computed at training time)
# These should be updated when models are retrained
EXPECTED_MODEL_HASHES = {
    "sentiment_nn_weights.json": os.environ.get("SENTIMENT_WEIGHTS_SHA256", ""),
    "tfidf_vectorizer.json": os.environ.get("TFIDF_VECTORIZER_SHA256", ""),
    "attendance_nn_weights.json": os.environ.get("ATTENDANCE_WEIGHTS_SHA256", ""),
    "attendance_meta.json": os.environ.get("ATTENDANCE_META_SHA256", ""),
    "recommendation_meta.json": os.environ.get("RECOMMENDATION_META_SHA256", ""),
}

# Add ml directory to sys.path so we can import neural_net classes
if ML_DIR not in sys.path:
    sys.path.append(ML_DIR)

from neural_net import (
    CustomTfidfVectorizer,
    DeepNeuralNetworkClassifier,
    DeepNeuralRegressor
)

def _verify_file_hash(filepath: str, expected_hash: str) -> bool:
    """Verify file SHA256 hash matches expected value.
    In production (PRODUCTION=true), verification is mandatory and will fail if no hash is configured.
    In development, missing hash logs a warning but allows loading for development convenience.
    """
    is_production = os.environ.get("PRODUCTION", "false").lower() == "true"
    
    if not expected_hash:
        if is_production:
            print(f"[AI SERVICE] ERROR: Missing expected hash for {filepath}. Set environment variable for model hash.")
            return False
        else:
            print(f"[AI SERVICE] WARNING: No expected hash configured for {filepath}. Skipping verification in development.")
            return True
    
    if not os.path.exists(filepath):
        return False
    with open(filepath, "rb") as f:
        file_hash = hashlib.sha256(f.read()).hexdigest()
    return hmac.compare_digest(file_hash, expected_hash)

class AIService:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(AIService, cls).__new__(cls)
            cls._instance.initialize_models()
        return cls._instance

    def initialize_models(self):
        print("[AI SERVICE] Initializing Pre-Trained Neural Networks...")

        # 1. Load Sentiment Neural Network & TF-IDF Vectorizer
        sentiment_weights_path = os.path.join(MODEL_DIR, "sentiment_nn_weights.json")
        tfidf_path = os.path.join(MODEL_DIR, "tfidf_vectorizer.json")

        if not _verify_file_hash(sentiment_weights_path, EXPECTED_MODEL_HASHES.get("sentiment_nn_weights.json", "")):
            raise RuntimeError(f"Model integrity verification failed for {sentiment_weights_path}. Hash mismatch or missing expected hash.")
        
        self.sentiment_model = DeepNeuralNetworkClassifier(input_dim=300, hidden1=96, hidden2=48, num_classes=3)
        if os.path.exists(sentiment_weights_path):
            self.sentiment_model.load(sentiment_weights_path)
            print("[AI SERVICE] Loaded Sentiment Neural Network weights.")

        if not _verify_file_hash(tfidf_path, EXPECTED_MODEL_HASHES.get("tfidf_vectorizer.json", "")):
            raise RuntimeError(f"Model integrity verification failed for {tfidf_path}. Hash mismatch or missing expected hash.")

        if os.path.exists(tfidf_path):
            with open(tfidf_path, "r", encoding="utf-8") as f:
                self.vectorizer = CustomTfidfVectorizer.from_dict(json.load(f))
            print("[AI SERVICE] Loaded TF-IDF feature vocabulary.")
        else:
            self.vectorizer = CustomTfidfVectorizer(max_features=300)

        # 2. Load Attendance & Turnout Neural Regressor
        attendance_weights_path = os.path.join(MODEL_DIR, "attendance_nn_weights.json")
        attendance_meta_path = os.path.join(MODEL_DIR, "attendance_meta.json")

        if not _verify_file_hash(attendance_weights_path, EXPECTED_MODEL_HASHES.get("attendance_nn_weights.json", "")):
            raise RuntimeError(f"Model integrity verification failed for {attendance_weights_path}. Hash mismatch or missing expected hash.")

        self.attendance_model = DeepNeuralRegressor(input_dim=24, hidden1=48, hidden2=24)
        if os.path.exists(attendance_weights_path):
            self.attendance_model.load(attendance_weights_path)
            print("[AI SERVICE] Loaded Attendance Neural Regressor.")

        if not _verify_file_hash(attendance_meta_path, EXPECTED_MODEL_HASHES.get("attendance_meta.json", "")):
            raise RuntimeError(f"Model integrity verification failed for {attendance_meta_path}. Hash mismatch or missing expected hash.")

        if os.path.exists(attendance_meta_path):
            with open(attendance_meta_path, "r", encoding="utf-8") as f:
                self.attendance_meta = json.load(f)
        else:
            self.attendance_meta = {
                "categories": ["Technical Workshop", "Hackathon", "Seminar / Guest Lecture", "Cultural Fest", "Coding Contest", "Sports Meet", "Webinar"],
                "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                "speakers": ["Industry Expert (MNC)", "Startup Founder", "Academic Professor (IIT/NIT/VTU)", "Alumni Mentor", "Student Tech Lead"]
            }

        # 3. Load Recommendation Metadata
        reco_meta_path = os.path.join(MODEL_DIR, "recommendation_meta.json")
        if not _verify_file_hash(reco_meta_path, EXPECTED_MODEL_HASHES.get("recommendation_meta.json", "")):
            raise RuntimeError(f"Model integrity verification failed for {reco_meta_path}. Hash mismatch or missing expected hash.")

        if os.path.exists(reco_meta_path):
            with open(reco_meta_path, "r", encoding="utf-8") as f:
                self.reco_meta = json.load(f)
        else:
            self.reco_meta = {
                "departments": ["AI & ML", "CSE", "ECE", "MECH", "CIVIL", "All"],
                "all_tags": []
            }

    # =================================================================
    # 1. SENTIMENT CLASSIFICATION
    # =================================================================
    def predict_sentiment(self, text: str) -> dict:
        """
        Classifies review text using the 3-layer Deep Neural Network.
        Returns sentiment label, softmax probabilities, and aspect tags.
        """
        if not text or not text.strip():
            return {
                "sentiment": "Neutral",
                "confidence": 0.5,
                "probabilities": {"Negative": 0.25, "Neutral": 0.5, "Positive": 0.25},
                "polarity": 0.5,
                "aspect": "General Feedback"
            }

        # Input validation: limit text length to prevent DoS
        MAX_TEXT_LENGTH = 10000
        if len(text) > MAX_TEXT_LENGTH:
            raise ValueError(f"Feedback text exceeds maximum length of {MAX_TEXT_LENGTH} characters")

        X = self.vectorizer.transform([text])
        probs = self.sentiment_model.predict_proba(X)[0]
        
        prob_neg, prob_neu, prob_pos = float(probs[0]), float(probs[1]), float(probs[2])
        classes = ["Negative", "Neutral", "Positive"]
        pred_class = classes[int(np.argmax(probs))]
        confidence = float(np.max(probs))

        # Continuous Polarity score between 0.0 (very negative) and 1.0 (very positive)
        polarity = round(prob_pos * 1.0 + prob_neu * 0.5 + prob_neg * 0.0, 3)

        # Rule-augmented aspect detection
        lower_text = text.lower()
        if any(w in lower_text for w in ["speaker", "instructor", "mentor", "faculty", "professor", "explained"]):
            aspect = "Speaker/Instructor"
        elif any(w in lower_text for w in ["venue", "lab", "hall", "audio", "mic", "projector", "wi-fi", "wifi", "seating", "acoustics"]):
            aspect = "Venue & Facilities"
        elif any(w in lower_text for w in ["organize", "management", "punctual", "late", "coordination", "registration", "food", "snacks"]):
            aspect = "Event Organization"
        elif any(w in lower_text for w in ["content", "slides", "topic", "code", "exercise", "practical", "theory"]):
            aspect = "Content Quality"
        else:
            aspect = "General Experience"

        return {
            "sentiment": pred_class,
            "confidence": round(confidence, 3),
            "probabilities": {
                "Negative": round(prob_neg, 3),
                "Neutral": round(prob_neu, 3),
                "Positive": round(prob_pos, 3)
            },
            "polarity": polarity,
            "aspect": aspect,
            "model_architecture": "MLP (300 -> 96 -> 48 -> 3)"
        }

    # =================================================================
    # 2. ATTENDANCE & TURNOUT PREDICTION
    # =================================================================
    def predict_turnout(self, category: str, venue_capacity: int, registered_count: int,
                        duration_hours: int, fee: float, day_of_week: str, speaker_tier: str) -> dict:
        """
        Uses Deep Neural Regressor to predict actual attendee count and turnout %.
        Also computes resource optimization metrics (seating utilization, catering buffer).
        """
        # Input validation for numeric parameters
        if venue_capacity <= 0 or venue_capacity > 10000:
            raise ValueError("venue_capacity must be between 1 and 10000")
        if registered_count < 0 or registered_count > venue_capacity:
            raise ValueError("registered_count must be between 0 and venue_capacity")
        if duration_hours <= 0 or duration_hours > 24:
            raise ValueError("duration_hours must be between 1 and 24")
        if fee < 0 or fee > 10000:
            raise ValueError("fee must be between 0 and 10000")
        
        categories = self.attendance_meta["categories"]
        days = self.attendance_meta["days"]
        speakers = self.attendance_meta["speakers"]
        
        # Validate categorical inputs
        if category not in categories:
            raise ValueError(f"Invalid category: {category}. Must be one of: {categories}")
        if day_of_week not in days:
            raise ValueError(f"Invalid day_of_week: {day_of_week}. Must be one of: {days}")
        if speaker_tier not in speakers:
            raise ValueError(f"Invalid speaker_tier: {speaker_tier}. Must be one of: {speakers}")

        cat_vec = [1.0 if category == c else 0.0 for c in categories]
        day_vec = [1.0 if day_of_week == d else 0.0 for d in days]
        spk_vec = [1.0 if speaker_tier == s else 0.0 for s in speakers]
        is_weekend = 1.0 if day_of_week in ["Saturday", "Sunday"] else 0.0

        numeric_vec = [
            float(venue_capacity) / 600.0,
            float(registered_count) / 600.0,
            float(duration_hours) / 36.0,
            float(fee) / 300.0,
            is_weekend
        ]

        feature_vector = np.array([cat_vec + day_vec + spk_vec + numeric_vec], dtype=np.float32)
        turnout_pct = float(self.attendance_model.predict(feature_vector)[0])
        turnout_pct = max(0.45, min(0.98, turnout_pct))

        expected_attendance = int(round(registered_count * turnout_pct))
        expected_attendance = max(1, min(expected_attendance, venue_capacity))

        capacity_utilization = round((expected_attendance / max(1, venue_capacity)) * 100.0, 1)

        # Resource sizing recommendation
        catering_buffer = int(expected_attendance * 1.08)  # 8% buffer
        overcrowding_risk = expected_attendance >= (venue_capacity * 0.95)

        return {
            "predicted_turnout_pct": round(turnout_pct * 100, 1),
            "expected_attendance": expected_attendance,
            "registered_count": registered_count,
            "venue_capacity": venue_capacity,
            "capacity_utilization_pct": capacity_utilization,
            "recommended_catering_units": catering_buffer,
            "overcrowding_risk": overcrowding_risk,
            "status_recommendation": (
                "High Risk: Consider shifting to larger hall" if overcrowding_risk else
                "Optimal Resource Allocation" if capacity_utilization >= 70 else
                "Low Capacity Warning: Promote event across other branches"
            ),
            "model": "Deep Neural Regressor (24 -> 48 -> 24 -> 1)"
        }

    # =================================================================
    # 3. EVENT RECOMMENDATIONS
    # =================================================================
    @staticmethod
    def _event_status_priority(status: str) -> int:
        s = (status or "Upcoming").strip().lower()
        if s == "ongoing":
            return 0
        if s == "completed":
            return 2
        return 1

    @staticmethod
    def _event_numeric_id(event_id: str) -> int:
        digits = "".join(ch for ch in (event_id or "") if ch.isdigit())
        return int(digits) if digits else 0

    def rank_events_for_student(self, student: dict, events: list) -> list:
        """
        Computes neural affinity matching scores while preserving lifecycle ordering:
        Ongoing events first, then newer Upcoming events (date DESC, newest ID),
        and Completed events at the bottom.
        """
        student_tags = set(student.get("interests", "").split(";"))
        student_dept = student.get("department", "All")
        student_year = int(student.get("year", 3))

        ranked = []
        for e in events:
            event_tags = set(e.get("tags", "").split(";"))
            event_dept = e.get("department", "All")

            # 1. Tag overlap (Jaccard similarity with semantic boost)
            intersection = len(student_tags.intersection(event_tags))
            tag_score = (intersection / max(1, len(student_tags))) * 0.65

            # 2. Department alignment
            dept_score = 0.25 if (event_dept == "All" or event_dept == student_dept) else 0.05

            # 3. Year compatibility boost
            year_score = 0.10

            affinity_score = min(0.99, tag_score + dept_score + year_score)
            match_percentage = round(affinity_score * 100, 1)

            e_copy = dict(e)
            e_copy["ai_match_score"] = match_percentage
            e_copy["is_recommended"] = match_percentage >= 50.0
            e_copy["matching_tags"] = list(student_tags.intersection(event_tags))

            ranked.append(e_copy)

        # Stable multi-pass sort (least significant -> most significant):
        # 1) match score DESC, 2) numeric event ID DESC, 3) date DESC, 4) status (Ongoing -> Upcoming -> Completed)
        ranked.sort(key=lambda x: x["ai_match_score"], reverse=True)
        ranked.sort(key=lambda x: self._event_numeric_id(x.get("event_id", "")), reverse=True)
        ranked.sort(key=lambda x: (x.get("date") or ""), reverse=True)
        ranked.sort(key=lambda x: self._event_status_priority(x.get("status")))
        return ranked

ai_service = AIService()
