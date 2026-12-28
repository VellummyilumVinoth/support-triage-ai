"""Local copy of the SageMaker registration gate (OWN CONTRIBUTION).

Reads the same config/release-criteria.json that scripts/pipeline-definition.py
turns into the pipeline's CheckReleaseCriteria condition step, and applies it to
an evaluation.json. Exit code 0 = would register, 1 = would be rejected.

Usage: python src/gate.py artifacts/evaluation.json
"""

import argparse
import json
from pathlib import Path

DEFAULT_CRITERIA = Path(__file__).resolve().parents[1] / "config/release-criteria.json"


def json_get(document, dotted_path):
    value = document
    for part in dotted_path.split("."):
        value = value[part]
    return value


def check(report, criteria):
    results = []
    for condition in criteria["conditions"]:
        value = float(json_get(report, condition["metric"]))
        results.append({
            "name": condition["name"],
            "value": round(value, 4),
            "threshold": condition["threshold"],
            "passed": value >= condition["threshold"],
        })
    return all(r["passed"] for r in results), results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--criteria", type=Path, default=DEFAULT_CRITERIA)
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    passed, results = check(report, json.loads(args.criteria.read_text()))
    for r in results:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"  [{mark}] {r['name']}: {r['value']} >= {r['threshold']}")
    verdict = "REGISTER (PendingManualApproval)" if passed else "REJECT (RejectBelowThreshold - not registered)"
    print(f"Gate decision for {report.get('modelVersion')}: {verdict}")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
