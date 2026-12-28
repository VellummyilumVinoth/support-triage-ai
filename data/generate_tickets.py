"""Generate the synthetic support-ticket dataset (OWN CONTRIBUTION).

Every ticket is fabricated from templates with a fixed seed, so the CSV is
reproducible and contains no real customer data. Training tickets are kept
free of personal data on purpose (data minimisation): the classifier only
needs the problem description. PII-bearing tickets live in events/ and are
used to test the foundation-model safety layer.

Usage:  python data/generate_tickets.py            # writes data/tickets.csv
"""

import csv
import random
from pathlib import Path

SEED = 2026
PER_TEAM = 60
# A few deliberately cross-team tickets keep the task from being trivially separable.
AMBIGUOUS_SHARE = 0.20
# Real helpdesk labels are noisy: agents sometimes file a ticket under the wrong team.
LABEL_NOISE = 0.05

PRODUCTS = ["the order API", "the payments API", "our public REST API", "the partner API",
            "the inventory API", "the GraphQL endpoint", "the mobile backend API", "our webhook API"]
ENVS = ["production", "staging", "the dev environment", "our EU region", "our US region"]
APPS = ["the mobile app", "the customer portal", "the admin console", "our internal dashboard"]
FLOWS = ["the Salesforce sync flow", "the order-to-ERP integration", "the nightly CSV import",
         "the Kafka consumer integration", "the invoice export flow", "the HR onboarding flow",
         "the SAP connector flow", "the Shopify order sync"]
OPENERS = ["", "", "Hi team, ", "Hello, ", "Urgent: ", "Quick question: ", "Following up: "]
CLOSERS = ["", "", " Please help.", " Can you check?", " This is blocking us.", " Thanks.",
           " Ticket raised by our ops team.", " Please advise."]
TIMES = ["since this morning", "for the last two hours", "after yesterday's release",
         "intermittently since Monday", "since the maintenance window", "right now"]

TEMPLATES = {
    "api_gateway": [
        "Requests to {product} return 429 Too Many Requests {time} even though we are under our quota",
        "{product} is returning 502 Bad Gateway in {env} {time}",
        "Gateway timeout 504 when calling {product} from {app} {time}",
        "Rate limiting policy on {product} is throttling legitimate traffic in {env}",
        "CORS preflight fails for {product} when called from {app}",
        "Latency on {product} jumped to several seconds {time}",
        "The API proxy for {product} drops the Authorization header before reaching our backend",
        "We published a new version of {product} but the gateway still routes to the old backend",
        "Custom domain for {product} shows a TLS certificate error in {env}",
        "API analytics dashboard shows no traffic for {product} {time} although calls succeed",
        "Spike arrest policy rejects bursts on {product} in {env}",
        "Response caching on {product} serves stale data {time}",
    ],
    "identity_access": [
        "Users cannot log in to {app} with SSO {time}",
        "OAuth token requests for {product} fail with invalid_client in {env}",
        "MFA codes are not being accepted when signing in to {app}",
        "We think an API key for {product} was leaked in a public repository and need it revoked",
        "Access tokens expire after five minutes instead of one hour in {env}",
        "A former employee still has admin access to {app}",
        "SAML assertion is rejected by the identity provider {time}",
        "Password reset emails for {app} are not arriving",
        "Role based permissions are not applied, read-only users can edit in {app}",
        "Suspicious login attempts from unknown locations on our admin account {time}",
        "JWT signature validation fails for tokens issued in {env}",
        "Need to rotate client secrets for {product} after a security review",
    ],
    "integration_runtime": [
        "{flow} fails with a mapping error {time}",
        "{flow} is stuck in retry and messages are piling up in {env}",
        "Deployment of {flow} to {env} fails with a build error",
        "{flow} drops records with special characters in the customer name field",
        "The scheduled trigger for {flow} did not run {time}",
        "Connector for {flow} reports connection refused to the target system",
        "{flow} processes duplicate messages after a restart",
        "Memory usage of the runtime running {flow} keeps growing until it crashes",
        "Data transformation in {flow} converts dates to the wrong timezone",
        "Dead letter queue for {flow} is filling up in {env}",
        "{flow} cannot read the file from the SFTP location {time}",
        "Logs for {flow} are missing in the observability view",
    ],
    "billing_account": [
        "We were charged twice for the monthly subscription",
        "The invoice shows usage for {product} that we did not consume",
        "Please explain the overage fee on our latest invoice",
        "We want to upgrade our plan to include more API calls",
        "Our credit card payment failed and the account shows suspended",
        "Need a copy of last quarter's invoices for our finance team",
        "Tax amount on the invoice is wrong for our country",
        "How do we cancel the add-on we no longer use",
        "Billing contact needs to be changed to our finance department",
        "We were billed for {env} although it was deleted last month",
        "The usage report does not match the amount charged",
        "Requesting a quote for an annual enterprise contract",
    ],
}

# Cross-team phrasing: the text mentions another team's vocabulary but the true owner is the label.
AMBIGUOUS = {
    "api_gateway": ["After the plan upgrade, {product} returns 429 errors in {env}",
                    "Token is valid but the gateway still rejects calls to {product}"],
    "identity_access": ["API calls to {product} fail with 401 after rotating the key {time}",
                        "Login to the billing page of {app} fails with an SSO error"],
    "integration_runtime": ["{flow} fails because the target API returns 504 {time}",
                            "{flow} cannot authenticate to the target system after the token change"],
    "billing_account": ["Our API calls are throttled because the account was moved to the free plan",
                        "Invoice shows charges for {flow} executions that failed"],
}


def fill(template, rng):
    body = template.format(product=rng.choice(PRODUCTS), env=rng.choice(ENVS), app=rng.choice(APPS),
                           flow=rng.choice(FLOWS), time=rng.choice(TIMES))
    body = body[0].upper() + body[1:]
    return f"{rng.choice(OPENERS)}{body}.{rng.choice(CLOSERS)}".strip()


def generate(seed=SEED, per_team=PER_TEAM):
    rng = random.Random(seed)
    rows, seen = [], set()
    for team, templates in TEMPLATES.items():
        count, tries = 0, 0
        while count < per_team:
            tries += 1
            if tries > per_team * 200:
                raise RuntimeError(f"not enough template variety for {team}")
            pool = AMBIGUOUS[team] if rng.random() < AMBIGUOUS_SHARE else templates
            text = fill(rng.choice(pool), rng)
            if text in seen:
                continue
            seen.add(text)
            rows.append({"text": text, "label": team})
            count += 1
    teams = sorted(TEMPLATES)
    for row in rows:
        if rng.random() < LABEL_NOISE:
            row["label"] = rng.choice([t for t in teams if t != row["label"]])
    rng.shuffle(rows)
    return rows


def main():
    out = Path(__file__).resolve().parent / "tickets.csv"
    rows = generate()
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["text", "label"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} synthetic tickets to {out}")


if __name__ == "__main__":
    main()
