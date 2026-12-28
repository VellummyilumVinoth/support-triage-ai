"""CLI: python -m triage [--offline] TICKET.json [TICKET.json ...]

Prints one JSON triage result per ticket on stdout; structured logs go to stderr.
"""

import argparse
import json
from pathlib import Path

from .service import build_service


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m triage", description=__doc__)
    parser.add_argument("tickets", nargs="+", type=Path)
    parser.add_argument("--offline", action="store_true",
                        help="use the local model artifact and mock FM/guardrail (no AWS calls)")
    args = parser.parse_args()
    service = build_service(offline=args.offline)
    exit_code = 0
    for path in args.tickets:
        try:
            ticket = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            print(json.dumps({"file": str(path), "status": "REJECTED", "reasons": [str(error)]}))
            exit_code = 1
            continue
        result = service.triage(ticket if isinstance(ticket, dict) else {})
        print(result.to_json())
        exit_code |= result.status == "REJECTED"
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
