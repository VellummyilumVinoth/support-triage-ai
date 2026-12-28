"""Train the ticket-routing classifier (TF-IDF + logistic regression).

Adapted from rav94/sagemaker-ai-signal-to-action-workshop (MIT). Changes (own work):
support-ticket dataset, artifact name, and TRIAGE_DEGRADE=shuffle_labels which
deliberately trains a bad candidate so the registration gate can be shown failing.
"""

from pathlib import Path
import os
import random

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.pipeline import Pipeline

from dataset import split_tickets

ROOT = Path(__file__).resolve().parents[1]
data_path = Path(os.environ.get("WORKSHOP_DATA_PATH", ROOT / "data/tickets.csv"))
X_train, X_test, y_train, y_test = split_tickets(data_path)

if os.environ.get("TRIAGE_DEGRADE") == "shuffle_labels":
    # Failure drill: break the text/label relationship so evaluation must reject this model.
    y_train = list(y_train)
    random.Random(7).shuffle(y_train)
    print("WARNING: TRIAGE_DEGRADE=shuffle_labels - training a deliberately bad candidate")

model = Pipeline([
    ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1)),
    ("classifier", LogisticRegression(max_iter=2000, C=5.0, random_state=42)),
])
model.fit(X_train, y_train)
if os.environ.get("WORKSHOP_EVALUATE_SEPARATELY") != "true":
    predictions = model.predict(X_test)
    print(f"Train: {len(X_train)} | Test: {len(X_test)}")
    print(classification_report(y_test, predictions, zero_division=0))
    print("Confusion matrix (labels sorted alphabetically):")
    print(model.classes_)
    print(confusion_matrix(y_test, predictions, labels=model.classes_))

model_dir = Path(os.environ.get("WORKSHOP_MODEL_DIR", ROOT / "artifacts"))
artifact = model_dir / "ticket_classifier.joblib"
artifact.parent.mkdir(parents=True, exist_ok=True)
joblib.dump(model, artifact)
if version := os.environ.get("WORKSHOP_MODEL_VERSION"):
    (model_dir / "model-version.txt").write_text(f"{version}\n", encoding="utf-8")
print(f"Saved model to: {artifact}")
