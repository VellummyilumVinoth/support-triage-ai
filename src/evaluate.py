"""Evaluate a trained artifact on the held-out ticket split.

Adapted from rav94/sagemaker-ai-signal-to-action-workshop (MIT). Own changes: the
report now carries macro-F1, identity_access recall and the minimum per-class
recall that config/release-criteria.json gates on, plus per-class detail.
"""

import argparse
import json
from pathlib import Path
import tarfile

import joblib
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

from dataset import split_tickets

SECURITY_TEAM = "identity_access"


def archive_member(archive, name):
    for member in archive.getmembers():
        if member.isfile() and member.name.removeprefix("./") == name:
            return archive.extractfile(member)
    raise ValueError(f"Missing {name} in model archive")


def build_report(model, version, texts, labels):
    predictions = model.predict(texts)
    report = classification_report(labels, predictions, output_dict=True, zero_division=0)
    classes = sorted(set(labels))
    recalls = {team: report[team]["recall"] for team in classes}
    return {
        "modelVersion": version,
        "test_count": len(labels),
        "multiclass_classification_metrics": {
            "accuracy": {"value": accuracy_score(labels, predictions)},
            "macro_f1": {"value": report["macro avg"]["f1-score"]},
            "identity_access_recall": {"value": recalls.get(SECURITY_TEAM, 0.0)},
            "min_class_recall": {"value": min(recalls.values())},
        },
        "per_class_recall": recalls,
        "confusion_matrix": {
            "labels": classes,
            "matrix": confusion_matrix(labels, predictions, labels=classes).tolist(),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    with tarfile.open(args.model, "r:gz") as archive:
        with archive_member(archive, "ticket_classifier.joblib") as model_file:
            model = joblib.load(model_file)
        with archive_member(archive, "model-version.txt") as version_file:
            version = version_file.read().decode().strip()

    _, texts, _, labels = split_tickets(args.data)
    result = build_report(model, version, texts, labels)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
