from __future__ import annotations

import json

import joblib
from django.conf import settings

HIGH_RISK_THRESHOLD = 0.70
MODERATE_RISK_THRESHOLD = 0.40


class Predictor:
    def __init__(self, model_path=None):
        model_path = model_path or settings.BASE_DIR / "ml_models" / "model.joblib"
        self.model = joblib.load(model_path)
        features_path = model_path.with_name("features.json")
        self.feature_columns = json.loads(features_path.read_text())

    def predict(self, feature_vector):
        values = [feature_vector[column] for column in self.feature_columns]
        probability = float(self.model.predict_proba([values])[0][1])
        return probability

    def predict_record(self, feature_vector):
        probability = self.predict(feature_vector)
        if probability >= HIGH_RISK_THRESHOLD:
            risk_level = "HIGH"
        elif probability >= MODERATE_RISK_THRESHOLD:
            risk_level = "MODERATE"
        else:
            risk_level = "LOW"
        risk_score = round(probability * 100, 2)
        return probability, risk_level, risk_score

    @property
    def version(self):
        metrics_path = settings.BASE_DIR / "ml_models" / "metrics.json"
        if metrics_path.exists():
            return json.loads(metrics_path.read_text()).get("model_version", "unknown")
        return "unknown"