#!/usr/bin/env python3
"""Freeze prospective dev/test choices without any API call.

Example:
  python3 scripts/freeze_development.py --methods rules random coverage combined relations prompt \
      --budget-ratio 0.6 --repeat-ids 0 1 2 --selection-config experiments/dev_config.json

The config file is optional: omitting it explicitly freezes an untuned default.
An existing freeze is never overwritten. Use --output for a new version, and
pass that same path to run_pilot.py --freeze-file.
"""

import argparse
import json
from pathlib import Path

from run_pilot import ROOT, Lab, load_local_env, build_freeze, read_json, save, DEFAULT_METHODS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev-task", action="append", default=[])
    parser.add_argument("--test-task", action="append", default=[])
    parser.add_argument("--methods", nargs="+", default=DEFAULT_METHODS)
    parser.add_argument("--budget-ratio", type=float, default=0.6)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--repeat-ids", nargs="+", type=int, default=[0])
    parser.add_argument("--query-limit", type=int, default=0)
    parser.add_argument("--selection-config", type=Path)
    parser.add_argument("--allow-unverified", action="store_true", help="Freeze an exploratory holdout study; never formal efficacy evidence")
    parser.add_argument("--output", type=Path, default=ROOT / "experiments/development_freeze.json")
    parser.add_argument("--plan-only", action="store_true", help="Print the proposed freeze without writing")
    args = parser.parse_args()
    load_local_env()
    lab = Lab(ROOT)
    try:
        if args.output.exists() and not args.plan_only:
            raise ValueError("A freeze already exists; choose a new --output version instead of overwriting it.")
        config = read_json(args.selection_config) if args.selection_config else None
        record = build_freeze(lab, ROOT, methods=args.methods, budget_ratio=args.budget_ratio,
                              seed=args.seed, repeat_ids=args.repeat_ids, dev_ids=args.dev_task,
                              test_ids=args.test_task, selection_config=config, query_limit=args.query_limit,
                              allow_unverified=args.allow_unverified)
        if not args.plan_only:
            save(args.output, record)
        print(json.dumps({"written": not args.plan_only, "path": str(args.output), "freeze": record}, ensure_ascii=False, indent=2))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
