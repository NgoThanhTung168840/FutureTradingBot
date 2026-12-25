#!/usr/bin/env python
import argparse
import json
import sys

from bottrading.art_execution_host import HostError, process_job, self_test


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--protected-root", required=True)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--job")
    args = parser.parse_args()
    try:
        if args.self_test:
            print(json.dumps(self_test(args.protected_root), sort_keys=True)); return 0
        if not args.job:
            raise HostError("job required unless --self-test")
        job = json.loads(open(args.job, encoding="utf-8").read())
        print(json.dumps(process_job(job, protected_root=args.protected_root), sort_keys=True)); return 0
    except (OSError, json.JSONDecodeError, HostError, ValueError) as exc:
        print(json.dumps({"passed": False, "status": "REJECTED", "reason": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
