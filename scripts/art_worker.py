#!/usr/bin/env python
"""Structured, no-shell local ART worker entrypoint."""
import argparse
import json
import sys

from bottrading.art_worker import WorkerPolicyError, authorize


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("job", help="path to a structured JSON job")
    args = parser.parse_args()
    try:
        job = json.loads(open(args.job, encoding="utf-8").read())
        print(json.dumps(authorize(job), sort_keys=True))
        return 0
    except (OSError, json.JSONDecodeError, WorkerPolicyError) as exc:
        print(json.dumps({"authorized": False, "status": "REJECTED", "reason": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
