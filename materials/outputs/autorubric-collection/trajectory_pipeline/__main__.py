"""Run from the directory containing trajectory_pipeline/."""

import argparse
from pathlib import Path
import sys

from .collector import run
from .merge import merge
from .protocol import COUNTS, PACKAGE, Study, prepare, read


def show(study):
    jobs = list(study.jobs(0))
    support = sum(j["role"] == "support" for j in jobs)
    n = len(study.tasks)
    print(f"{study.domain}  cases={n}  support={support*n}  query={(len(jobs)-support)*n}"
          f"  episodes={n*len(jobs)}  study={study.identity}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="AutoRubric agent trajectory collection")
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "plan", "run", "merge"):
        p = sub.add_parser(action)
        p.add_argument("--domain", choices=COUNTS, required=action != "plan")
        p.add_argument("--data", type=Path, default=Path("manifests"))
        if action != "prepare":
            p.add_argument("--plan", type=Path, default=PACKAGE / "experiment.json")
        if action in ("prepare", "run"):
            p.add_argument("--worker", type=Path, default=Path("worker.json"))
        if action in ("run", "merge"):
            p.add_argument("--out", type=Path, required=True)
        if action == "run":
            p.add_argument("--model", required=True, help="model alias in the shared experiment plan")
            p.add_argument("--shard", default="0/1", help="zero-based partition, e.g. 0/4")
            p.add_argument("--limit", type=int, help="max new episodes in this invocation")
            p.add_argument("--repeat", type=int, help="run only this trial number, starting at 1")
            p.add_argument("--task", action="append", help="restrict to this case ID, repeatable")
            p.add_argument("--budget-usd", type=float, default=0, help="cumulative per output directory")
        if action == "merge":
            p.add_argument("sources", type=Path, nargs="+", help="worker output directories for one domain")
            p.add_argument("--panel", default="multi", help="multi or alias of one repeated support model")
    args = parser.parse_args(argv)
    if args.action == "prepare":
        opts = read(args.worker).get(args.domain, {}) if args.worker.exists() else {}
        bundle = prepare(args.domain, opts, args.data / (args.domain + ".json"))
        print(f"{args.domain}  cases={len(bundle['tasks'])}  sha256={bundle['sha256']}")
        return 0
    plan = read(args.plan)
    for domain in [args.domain] if args.domain else COUNTS:
        study = Study(domain, plan, read(args.data / (domain + ".json")))
        show(study)
        if args.action == "run":
            return run(study, args)
        if args.action == "merge":
            return merge(study, args)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, RuntimeError, ImportError, TypeError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
