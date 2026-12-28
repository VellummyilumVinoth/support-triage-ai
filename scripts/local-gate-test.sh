#!/usr/bin/env bash
# Local failure test for the registration gate (OWN CONTRIBUTION).
# Trains a normal candidate and a deliberately broken one (TRIAGE_DEGRADE=shuffle_labels),
# evaluates both exactly like the pipeline's EvaluateModel step, and applies
# config/release-criteria.json - the same thresholds the SageMaker condition step uses.
# Passes only if the good candidate would be registered AND the bad one rejected.
set -euo pipefail
cd "$(dirname "$0")/.."
py="${WORKSHOP_PYTHON:-python}"
out="${TMPDIR:-/tmp}/triage-gate-test"
rm -rf "$out" && mkdir -p "$out"

candidate() {
  local version="$1" degrade="$2" dir="$out/$1"
  TRIAGE_DEGRADE="$degrade" WORKSHOP_MODEL_DIR="$dir" WORKSHOP_EVALUATE_SEPARATELY=true \
    WORKSHOP_PYTHON="$py" bash scripts/package-model.sh "$version" >/dev/null
  "$py" src/evaluate.py --model "$dir/model.tar.gz" --data data/tickets.csv --report "$dir/evaluation.json" >/dev/null
  echo "== Candidate $version ${degrade:+(degraded: $degrade)}"
  "$py" src/gate.py "$dir/evaluation.json"
}

candidate good-candidate "" || { echo "UNEXPECTED: the good candidate was rejected" >&2; exit 1; }
echo
if candidate broken-candidate shuffle_labels; then
  echo "UNEXPECTED: the broken candidate passed the gate" >&2
  exit 1
fi
echo
echo "Gate test passed: the good candidate registers, the broken candidate is rejected before the Model Registry."
