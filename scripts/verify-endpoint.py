"""Post-deployment verification of the live endpoint (OWN CONTRIBUTION).

Run by the deployment workflow after CloudFormation reports success. A release is
only "verified" if the endpoint is InService, answers every probe with the response
contract, reports the approved modelVersion, routes the canary tickets to the
expected teams, and meets the latency budget.
"""

import argparse
import json
import statistics
import sys
import time

import boto3

CANARIES = [
    ("429 errors on the order API even though we are under quota", "api_gateway"),
    ("We were charged twice for the monthly subscription", "billing_account"),
    ("Users cannot log in with SSO since this morning", "identity_access"),
    ("The Salesforce sync flow fails with a mapping error", "integration_runtime"),
]
TEAMS = {team for _, team in CANARIES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--p95-ms", type=float, default=1500, help="client-side round-trip budget")
    args = parser.parse_args()

    sm = boto3.client("sagemaker")
    status = sm.describe_endpoint(EndpointName=args.endpoint)["EndpointStatus"]
    runtime = boto3.client("sagemaker-runtime")
    latencies, failures = [], []
    for _ in range(args.rounds):
        for text, expected_team in CANARIES:
            started = time.perf_counter()
            response = runtime.invoke_endpoint(EndpointName=args.endpoint, ContentType="application/json",
                                               Body=json.dumps({"message": text}).encode())
            latencies.append((time.perf_counter() - started) * 1000)
            result = json.loads(response["Body"].read())
            if result.get("modelVersion") != args.expected_version:
                failures.append(f"modelVersion {result.get('modelVersion')} != {args.expected_version}")
            if result.get("team") not in TEAMS or not 0 <= result.get("score", -1) <= 1:
                failures.append(f"contract violation: {result}")
            elif result["team"] != expected_team:
                failures.append(f"canary '{text[:30]}...' routed to {result['team']}, expected {expected_team}")
    p95 = statistics.quantiles(latencies, n=20)[18] if len(latencies) >= 2 else latencies[0]
    summary = {"endpoint": args.endpoint, "status": status, "modelVersion": args.expected_version,
               "requests": len(latencies), "p50_ms": round(statistics.median(latencies), 1),
               "p95_ms": round(p95, 1), "failures": sorted(set(failures))}
    print(json.dumps(summary, indent=2))
    if status != "InService" or failures or p95 > args.p95_ms:
        print("Deployed model verification FAILED", file=sys.stderr)
        return 1
    print("Deployed model verification passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
