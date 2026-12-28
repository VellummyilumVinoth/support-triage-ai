"""Deterministic split shared by training and pipeline evaluation.

Adapted from rav94/sagemaker-ai-signal-to-action-workshop (MIT): same stratified
75/25 split, now reading the synthetic support-ticket CSV.
"""

import csv

from sklearn.model_selection import train_test_split


def read_tickets(path):
    with path.open(newline="", encoding="utf-8") as data:
        rows = list(csv.DictReader(data))
    return [row["text"] for row in rows], [row["label"] for row in rows]


def split_tickets(path):
    texts, labels = read_tickets(path)
    return train_test_split(texts, labels, test_size=0.25, random_state=42, stratify=labels)
