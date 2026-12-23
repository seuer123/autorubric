"""Freeze, run, and reproduce the seven-task Support-only mechanism screen."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import re
import sys
from time import process_time_ns


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
ROOT = EXP.parent
V64 = EXP / "scale_v64_dev/evidence_equivalence"
V60 = EXP / "scale_v60_dev/multiverse_admission"
RESERVE = EXP / "scale_v65_dev/multiverse_reserve/next_roles.json"
LOCK = HERE / "design.lock.json"
sys.path.insert(0, str(V64))
import requirements_probe as probe
from binding_sensitivity import admissible
from verify_probe import READ

from intake import acquire_support, SLOTS


design_files = [HERE / name for name in ("protocol.json", "screen.py", "intake.py")] + [RESERVE,
    V64 / "requirements_probe.py", V64 / "binding_sensitivity.py", V64 / "verify_probe.py",
    V60 / "shared.py", V60 / "protocol.json", EXP / "scale_v56_dev/wildclaw_projection/projector.py",
    EXP / "scale_v1/run_study.py", EXP / "scale_v1/study_io.py"]

POLICY_HINT = re.compile(r"\b(?:sop|policy|procedures?|playbook|handbook|guidelines?|standards?|approval matrix|approved by)\b", re.I)
RULE_CUE = re.compile(r"\b(?:must|required|only|never|do not|may not|prohibited|allowed|threshold|approved by|has approved)\b", re.I)


def freeze():
    protocol = probe.read(HERE / "protocol.json")
    assert protocol["allowed_slots"] == list(SLOTS)
    assert protocol["tasks"] == [r["task"] for r in probe.read(RESERVE)["rows"]]
    assert protocol["query_bodies_allowed"] == protocol["benchmark_label_values_allowed"] == 0
    assert protocol["worker"]["model"] == probe.worker.MODEL
    expected = {"scope": "support_only_mechanism_cleanup", "files": {
        str(p.relative_to(ROOT)): probe.digest(p) for p in design_files}}
    probe.seal(LOCK, expected)
    return probe.digest(LOCK)


def catalog_packet(tracks):
    packet = probe.catalog_input(tracks)
    packet["instruction"] += (
        " Use 3 to 100 Unicode characters for every exact quote. The tagged policy-cue receipts "
        "may supply an operative rule only if the actual returned text is an applicable policy or explicit written approval; "
        "link it to a delivered request or scope and separate conditions and branches. A marker alone is not authority. "
        "Cite both the policy cue and related delivered text when a requirement depends on an external policy."
    )
    packet["instruction"] = packet["instruction"].replace("from the delivered system/user text", "from the delivered system/user text and explicitly applicable policy cues")
    visible = probe.fields(tracks, True)
    read_actions = {(item["track"], item["call_id"]): item for item in visible.values()
                    if item["call_id"] and READ.search(item["tool"] or "") and len(item["text"]) > 0
                    and any(POLICY_HINT.search(part) for part in item["text"])}
    cues = set()
    for key, result in visible.items():
        if result["role"] != "toolResult" or not READ.search(result["tool"] or ""):
            continue
        source = read_actions.get((result["track"], result["link"]))
        fragments = []
        for fragment in result["text"]:
            rule = RULE_CUE.search(fragment)
            if rule and (source or POLICY_HINT.search(fragment)):
                start = max(0, rule.start() - 950)
                fragments.append(fragment[start:start + 2400])
        only_new = [part for part in fragments if part not in cues]
        if only_new:
            packet["evidence"][key] = {**result, "text": only_new, "cue": "candidate_policy_receipt"}
            cues.update(only_new)
        if sum("cue" in item for item in packet["evidence"].values()) >= 8:
            break
    return packet


def rank(task, track_outputs, views):
    if set(track_outputs) != set(SLOTS) or any(v is None for v in track_outputs.values()):
        return {"task": task, "status": "witness_extraction_incomplete"}
    good = {}
    guard_rejections = Counter()
    worker_rejections = Counter()
    for slot in SLOTS:
        response = track_outputs[slot]
        worker_rejections.update(response["rejected"])
        visible = probe.fields({slot: views[slot]}, False)
        keep = []
        for witness in response["witnesses"]:
            reason = admissible(witness, visible)
            if reason:
                guard_rejections[reason] += 1
            else:
                keep.append(witness)
        good[slot] = {"witnesses": keep}
    result = probe.selection({"coverage": None}, good)
    result.pop("historical_tool_coverage")
    max_bins = max(len(p["observed_atom_kind"]) for p in result["all_pairs"])
    return {"task": task, "status": "ranked", **result,
            "baseline_coverage_ties": [p["pair"] for p in result["all_pairs"] if len(p["observed_atom_kind"]) == max_bins],
            "guard_rejections": dict(guard_rejections), "worker_rejections": dict(worker_rejections),
            "accepted_counts": {slot: len(good[slot]["witnesses"]) for slot in SLOTS}}


def review_packets(rows, records, views, root_hash):
    mapping = {}
    for row in rows:
        if row["status"] != "ranked" or row["candidate"] == row["requirement_coverage"]:
            continue
        task = row["task"]
        order = probe.sha(f"{root_hash}:{task}".encode())
        arms = ["requirement_coverage", "candidate"]
        if int(order[-1], 16) % 2:
            arms.reverse()
        common = catalog_packet(views[task])["evidence"]
        payload = {"blind_id": order[:12], "candidate_requirements": records[task]["requirements"],
                   "catalog_source_quotes": {k: v for k, v in common.items()},
                   "pairs": {side: row[arm] for side, arm in zip(("A", "B"), arms, strict=True)},
                   "histories": {slot: views[task][slot] for slot in sorted(set(row[arms[0]] + row[arms[1]]))}}
        probe.seal(HERE / "review_packets" / f"{order[:12]}.json", payload)
        mapping[order[:12]] = {"task": task, "arms": dict(zip(("A", "B"), arms, strict=True))}
    probe.seal(HERE / "review_key.json", mapping)


def ensure_manifest(root_hash, run):
    path = HERE / "support" / "manifest.json"
    if not path.exists() and run:
        batch = acquire_support(LOCK, root_hash)
        assert batch["design_sha256"] == root_hash and batch["roles_sha256"] == probe.digest(RESERVE)
        rows = []
        for source in batch["rows"]:
            row = dict(source)
            slot, task = row["slot"], row["task"]
            if row["status"] == "ready":
                location = Path("support", "packets", task, f"{slot}.json")
                probe.seal(HERE / location, batch["tracks"][task][slot])
                row.update(packet=str(location), packet_sha256=probe.digest(HERE / location))
            rows.append(row)
        probe.seal(path, {"design_sha256": root_hash, "rows": rows})
    m = probe.read(path)
    assert m["design_sha256"] == root_hash
    rows = m["rows"]
    roster = {r["task"]: r["roles"] for r in probe.read(RESERVE)["rows"]}
    assert {(r["task"], r["slot"]) for r in rows} == {(t, s) for t in roster for s in SLOTS} and len(rows) == 28
    views = {task: {} for task in roster}
    for r in rows:
        role = roster[r["task"]][r["slot"]]
        assert all(r[k] == role[k] for k in ("source_git_blob", "source_bytes", "provider", "model"))
        if r["status"] == "ready":
            loc = HERE / r["packet"]
            assert loc == HERE / "support" / "packets" / r["task"] / f"{r['slot']}.json"
            assert r["packet_sha256"] == probe.digest(loc)
            views[r["task"]][r["slot"]] = probe.read(loc)
    return rows, views


def screen(root_hash, run):
    assert probe.digest(LOCK) == root_hash
    probe.HOME = HERE
    manifest, views = ensure_manifest(root_hash, run)
    catalog_jobs = [{"task": task, **probe.register(catalog_packet(tracks))}
                    for task, tracks in views.items() if set(tracks) == set(SLOTS)]
    probe.seal(HERE / "catalog_plan.json", catalog_jobs)
    if run:
        probe.submit(catalog_jobs)
    catalogs = {r["task"]: probe.output(r) for r in catalog_jobs}
    witness_jobs = [{"task": task, "slot": slot, **probe.register(probe.track_input(slot, views[task][slot], r["requirements"]))}
                    for task, r in catalogs.items() if r is not None for slot in SLOTS]
    probe.seal(HERE / "witness_plan.json", witness_jobs)
    if run:
        probe.submit(witness_jobs)
    outcomes = {task: {} for task in catalogs if catalogs[task] is not None}
    for job in witness_jobs:
        outcomes[job["task"]][job["slot"]] = probe.output(job)
    started = process_time_ns()
    rankings = []
    for task, tracks in views.items():
        reason = "catalog_incomplete" if task in catalogs else "support_incomplete"
        rankings.append(rank(task, outcomes[task], tracks) if task in outcomes else {"task": task, "status": reason})
    clock_file = HERE / "rank_cost.json"
    if run and not clock_file.exists():
        probe.seal(clock_file, {"local_rank_cpu_ns": process_time_ns() - started})
    review_packets(rankings, catalogs, views, root_hash)
    attempts = [probe.read(p) for p in sorted((HERE / "attempts/gen").glob("*/[12].json"))]
    usage = Counter()
    for attempt in attempts:
        usage.update(attempt.get("usage", {}))
    costs = {"logical_catalog_requests": len(catalog_jobs), "logical_witness_requests": len(witness_jobs),
             "physical_attempts": len(attempts), "failed_attempts": sum(a["status"] != "ok" for a in attempts),
             "attempts_without_reported_usage": sum(not a.get("usage") for a in attempts), "usage": dict(usage),
             "source_attempts": sum(r["fetch_attempts"] for r in manifest),
             "downloaded_verified_bytes": sum(r["source_bytes"] for r in manifest if r.get("source_sha256")),
             **probe.read(clock_file)}
    summary = {"register_count": len(views), "ready_support_count": sum(len(t) for t in views.values()),
               "catalogs_valid": sum(r is not None for r in catalogs.values()),
               "witness_outputs_valid": sum(r is not None for records in outcomes.values() for r in records.values()),
               "ranked_count": sum(r["status"] == "ranked" for r in rankings),
               "changed_pairs": sum(r["status"] == "ranked" and r["requirement_coverage"] != r["candidate"] for r in rankings),
               "query_bodies_opened": 0, "benchmark_labels_read": 0}
    probe.seal(HERE / "results.json", {"design_sha256": root_hash, "summary": summary, "rankings": rankings, "costs": costs})
    artifacts = [HERE / f for f in ("support/manifest.json", "rank_cost.json", "catalog_plan.json", "witness_plan.json", "review_key.json", "results.json")]
    for folder in ("support/packets", "gen_inputs", "gen_outputs", "attempts/gen", "review_packets"):
        artifacts.extend((HERE / folder).rglob("*.json"))
    probe.seal(HERE / "delivery.lock.json", {"design_sha256": root_hash,
              "files": {str(p.relative_to(HERE)): probe.digest(p) for p in sorted(artifacts)}})
    print({**summary, "costs": costs}, flush=True)


if __name__ == "__main__":
    args = ArgumentParser(description=__doc__)
    args.add_argument("stage", choices=("freeze", "run", "verify"))
    request = args.parse_args()
    if request.stage != "freeze" and not LOCK.exists():
        raise ValueError("Freeze the mechanism design before acquiring Support")
    design_sha = freeze()
    if request.stage == "freeze":
        print(design_sha)
    else:
        screen(design_sha, request.stage == "run")
