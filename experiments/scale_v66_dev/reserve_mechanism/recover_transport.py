"""Run a separately locked, exact-packet continuation after transport failures."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path

import screen


HERE, probe = screen.HERE, screen.probe
RECOVERY = HERE / "transport_recovery"


def attempt_path(home, job, attempt):
    return home / "attempts" / "gen" / job["key"] / f"{attempt}.json"


def freeze_plan():
    root_hash = screen.freeze()
    delivery = probe.read(HERE / "delivery.lock.json")
    assert delivery["design_sha256"] == root_hash
    assert all(probe.digest(HERE / p) == h for p, h in delivery["files"].items())
    jobs = probe.read(HERE / "witness_plan.json")
    pending, existing = [], []
    for job in jobs:
        packet = Path("gen_inputs", job["key"] + ".json")
        if (HERE / "gen_outputs" / packet.name).is_file():
            existing.append(job)
            continue
        paths = [attempt_path(HERE, job, i) for i in (1, 2)]
        trials = [probe.read(p) for p in paths]
        assert all(t["status"] == "failed" and not t.get("usage") and not t.get("raw_answer")
                   and ("workspace routing discovery failed" in t.get("transport_notes", [])
                        or "timed out after 360 seconds" in t["error"]) for t in trials)
        pending.append({**job, "input_sha256": delivery["files"][str(packet)],
                        "initial_failed_attempt_sha256": [delivery["files"][str(p.relative_to(HERE))] for p in paths]})
    assert len(pending) == 19 and len(existing) == 5
    shortages = Counter(job["task"] for job in pending)
    pending.sort(key=lambda job: (shortages[job["task"]], job["task"], job["slot"]))
    plan = {"scope": "Transport-only continuation, additional to the original per-packet cap. One extra attempt on identical input, unchanged worker and output validator. No Query, labels, replacement tasks or catalog retries.",
            "design_sha256": root_hash, "initial_delivery_sha256": probe.digest(HERE / "delivery.lock.json"),
            "code_sha256": probe.digest(Path(__file__)), "initial_successes": existing, "retried_jobs": pending,
            "canary": pending[0]["key"],
            "release_remaining_if": "The first exact-packet replay returns either a validated response or nonempty reported usage. Run remaining packets with at most two jobs concurrently. Otherwise report a stopped continuation."}
    probe.seal(RECOVERY / "plan.lock.json", plan)
    return plan


def prepare_jobs(plan):
    for job in plan["retried_jobs"]:
        path = Path("gen_inputs", f"{job['key']}.json")
        packet = probe.read(HERE / path)
        assert probe.digest(HERE / path) == job["input_sha256"] and probe.worker.key(packet) == job["key"]
        probe.seal(RECOVERY / path, packet)
        # Leave the worker's first local slot occupied by the unchanged prior receipt,
        # so its normal retry loop can make exactly one additional physical attempt.
        earlier = attempt_path(HERE, job, 1)
        carried = attempt_path(RECOVERY, job, 1)
        probe.worker.save(carried, probe.read(earlier))
        assert probe.digest(carried) == job["initial_failed_attempt_sha256"][0]


def extra_attempt(job):
    return attempt_path(RECOVERY, job, 2)


def submit(jobs):
    probe.worker.jdir = lambda _: RECOVERY
    probe.worker.checked_obj = probe.check
    os.environ["SCALE_JOB_WORK"] = str(RECOVERY / "workers")
    requests = [("v66transport", "gen", j["key"]) for j in jobs if not extra_attempt(j).exists()]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i, status in enumerate(pool.map(probe.worker.call_job, requests), 1):
            print(f"{i}/{len(requests)} {status}", flush=True)


def output(job, home):
    probe.HOME = home
    return probe.output(job)


def finish(plan):
    probe.HOME = HERE
    _, views = screen.ensure_manifest(plan["design_sha256"], False)
    catalogs = {j["task"]: output(j, HERE) for j in probe.read(HERE / "catalog_plan.json")}
    witnesses = {task: {} for task, result in catalogs.items() if result is not None}
    for home, jobs in ((HERE, plan["initial_successes"]), (RECOVERY, plan["retried_jobs"])):
        for job in jobs:
            witnesses[job["task"]][job["slot"]] = output(job, home)
    rankings = [screen.rank(task, witnesses[task], tracks) if task in witnesses else
                {"task": task, "status": "catalog_incomplete"} for task, tracks in views.items()]
    checked = [r for r in rankings if r["status"] == "ranked"]
    changed = [r for r in checked if r["candidate"] != r["requirement_coverage"]]
    attempts = [probe.read(extra_attempt(job)) for job in plan["retried_jobs"] if extra_attempt(job).exists()]
    usage = Counter()
    for attempt in attempts:
        usage.update(attempt.get("usage", {}))
    plan_hash = probe.digest(RECOVERY / "plan.lock.json")
    screen.HERE = RECOVERY
    try:
        screen.review_packets(rankings, catalogs, views, plan_hash)
    finally:
        screen.HERE = HERE
    result = {"plan_sha256": plan_hash, "rankings": rankings,
              "summary": {"register_count": len(views), "witness_outputs_valid": sum(
                  r is not None for group in witnesses.values() for r in group.values()), "ranked_count": len(checked),
                  "changed_pairs": len(changed), "new_attempts": len(attempts),
                  "new_attempts_without_reported_usage": sum(not r.get("usage") for r in attempts),
                  "new_usage": dict(usage), "query_bodies_opened": 0, "benchmark_labels_read": 0}}
    probe.seal(RECOVERY / "results.json", result)
    outputs = {str(p.relative_to(RECOVERY)): probe.digest(p) for p in sorted(RECOVERY.rglob("*.json"))
               if "workers" not in p.relative_to(RECOVERY).parts and p.name != "delivery.lock.json"}
    probe.seal(RECOVERY / "delivery.lock.json", {"files": outputs})
    print(result["summary"], flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("run", "verify"))
    args = parser.parse_args()
    if args.stage == "verify" and not (RECOVERY / "results.json").is_file():
        raise ValueError("No continuation results to verify")
    plan = freeze_plan()
    if args.stage == "run":
        prepare_jobs(plan)
        canary, *other = plan["retried_jobs"]
        assert canary["key"] == plan["canary"]
        print(f"Exact canary {canary['task']}/{canary['slot']}", flush=True)
        submit([canary])
        receipt = probe.read(extra_attempt(canary))
        if receipt.get("usage") or output(canary, RECOVERY) is not None:
            print(f"Route returned usage or validated output. Submitting {len(other)} remaining exact packets.", flush=True)
            submit(other)
        else:
            print("Canary has no reported model usage. Remaining packets were not resubmitted.", flush=True)
    finish(plan)


if __name__ == "__main__":
    main()
