"""The local registration-gate failure test required by the brief.

Trains a good candidate and a deliberately broken one (labels shuffled), evaluates
both on the held-out split exactly like the pipeline's EvaluateModel step, and
checks them against config/release-criteria.json - the same file the SageMaker
CheckReleaseCriteria step is generated from.
"""

import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CRITERIA = json.loads((ROOT / "config/release-criteria.json").read_text())


def build_candidate(tmp_path, version, degrade=""):
    model_dir = tmp_path / version
    env = dict(os.environ, WORKSHOP_MODEL_DIR=str(model_dir), WORKSHOP_MODEL_VERSION=version,
               WORKSHOP_EVALUATE_SEPARATELY="true", TRIAGE_DEGRADE=degrade)
    subprocess.run([sys.executable, str(ROOT / "src/train.py")], env=env, check=True, capture_output=True)
    archive = model_dir / "model.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in ("ticket_classifier.joblib", "model-version.txt"):
            tar.add(model_dir / name, arcname=name)
    report = model_dir / "evaluation.json"
    subprocess.run([sys.executable, str(ROOT / "src/evaluate.py"), "--model", str(archive),
                    "--data", str(ROOT / "data/tickets.csv"), "--report", str(report)],
                   check=True, capture_output=True)
    return report


def run_gate(report):
    return subprocess.run([sys.executable, str(ROOT / "src/gate.py"), str(report)], capture_output=True, text=True)


def test_good_candidate_passes_gate(tmp_path):
    gate = run_gate(build_candidate(tmp_path, "good-v1"))
    assert gate.returncode == 0, gate.stdout
    assert "REGISTER" in gate.stdout


def test_degraded_candidate_is_rejected(tmp_path):
    gate = run_gate(build_candidate(tmp_path, "bad-v1", degrade="shuffle_labels"))
    assert gate.returncode == 1, gate.stdout
    assert "REJECT" in gate.stdout and "[FAIL]" in gate.stdout


def test_pipeline_definition_uses_same_criteria():
    out = subprocess.run([sys.executable, str(ROOT / "scripts/pipeline-definition.py"), "bucket",
                          "s3://bucket/training-data/x/tickets.csv", "train@sha256:" + "a" * 64,
                          "serve@sha256:" + "b" * 64, "arn:aws:iam::123456789012:role/r", "group", "v1",
                          "ml.t3.large", "ml.t3.medium", "ml.t2.medium"],
                         capture_output=True, text=True, check=True)
    definition = json.loads(out.stdout)
    params = {p["Name"]: p["DefaultValue"] for p in definition["Parameters"]}
    assert params == {c["name"]: c["threshold"] for c in CRITERIA["conditions"]}
    gate = next(s for s in definition["Steps"] if s["Name"] == "CheckReleaseCriteria")
    paths = [c["LeftValue"]["Std:JsonGet"]["Path"] for c in gate["Arguments"]["Conditions"]]
    assert paths == [c["metric"] for c in CRITERIA["conditions"]]
    assert gate["Arguments"]["ElseSteps"][0]["Type"] == "Fail"
    assert gate["Arguments"]["IfSteps"][0]["Arguments"]["ModelApprovalStatus"] == "PendingManualApproval"
