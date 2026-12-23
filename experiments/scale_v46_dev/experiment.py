"""Prospective four-arm office comparison on the fixed 4S/2Q cohort."""

from argparse import ArgumentParser
import os
from pathlib import Path
import subprocess
import sys
from time import process_time_ns

from cohort import HERE, REPO, V44, need, read, sha
from method import choose, filter_supports, inherited_claim_instruction


sys.path.insert(0, str(V44))
import trial as inherited  # noqa: E402
from archive_view import compact  # noqa: E402


ARMS = ("random", "coverage", "same_pair", "candidate")
QUERY = ("Q1", "Q2")
LANES = ("reader_a", "reader_b")
lib, ENGINE = inherited.lib, inherited.ENGINE


def activate():
    inherited.activate()
    lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
    lib.wk.jdir = lambda _: HERE
    lib.ARMS = ENGINE.arms = list(ARMS)
    os.environ["SCALE_JOB_WORK"] = str(HERE / "_work")


def verify_files(lock_path, allowed_bases, allowed_root=None):
    lock = read(lock_path)
    files = set()
    for rel, digest in lock["files"].items():
        names = {(base / rel).resolve() for base in allowed_bases}
        found = {p for p in names if p.is_relative_to(allowed_root or REPO) and p.is_file() and sha(p) == digest}
        need(len(found) == 1, f"Missing or ambiguous frozen file {lock_path.name}/{rel}")
        files.update(found)
    return files


def registration():
    lock = HERE / "registration.lock.json"
    verified = verify_files(lock, (HERE, REPO))
    path = HERE / "registration.json"
    need(path in verified, "The roster is outside the freeze")
    value = read(path)
    need(len(value["tasks"]) == 10 and len({t["task"] for t in value["tasks"]}) == 10, "Registered roster changed")
    return value


def read_material(name):
    folder = HERE / name
    lock = folder / ("delivery.lock.json" if name == "support" else "material.lock.json")
    paths = verify_files(lock, (folder, HERE, REPO), folder)
    manifest = folder / "manifest.json"
    need(manifest in paths, "Unbound material manifest")
    content = read(manifest)
    bound = content.get("registration_sha256") or read(lock).get("registration_sha256")
    need(bound == sha(HERE / "registration.lock.json"), "Material came from a different enrollment")
    rows = {(r["task"], r.get("slot", r.get("query"))): r for r in content["rows"]}
    need(len(rows) == len(content["rows"]) == (40 if name == "support" else 10), "Material lane did not retain all registered slots")
    return lock, paths, rows


def projected(material, task, slot):
    lock, paths, rows = material
    row = rows[task["task"], slot]
    if not row.get("packet"):
        return None
    options = {(base / row["packet"]).resolve() for base in (lock.parent, HERE, REPO)} & paths
    need(len(options) == 1, "Role view not bound to lane")
    path, = options
    need(row["packet_sha256"] == sha(path), "Role view digest mismatch")
    source = task["support" if slot.startswith("S") else "queries"][slot]
    source_hash = row.get("source_git_blob", row.get("git_blob"))
    need(source_hash == source["blob"], "Role projection does not match its registered source")
    if row.get("prompt_git_blob") is not None:
        need(row["prompt_git_blob"] == task["prompt"]["blob"], "Public prompt object drifted")
    packet = read(path)
    need((packet["task"], packet["slot"]) == (task["task"], slot), "Role position changed")
    need(len(compact(packet)) == row["compact_bytes"] <= 56000, "Role cap or measurements changed")
    need(bool(packet["protocol"]["same_task_prompt_receipts"]), "Packet has no bound task readback")
    return packet


def prepare_generation():
    manifest = registration()
    support = read_material("support")
    rows, selections = [], []
    elapsed = 0
    for task in manifest["tasks"]:
        name = task["task"]
        material = {slot: projected(support, task, slot) for slot in task["support"]}
        started = process_time_ns()
        usable, excluded = filter_supports(material)
        chosen = choose(name, usable) if len(usable) >= 3 else None
        elapsed += process_time_ns() - started
        selections.append({"task": name, "family": task["family"], "accepted_supports": sorted(usable), "exclusions": excluded, "selection": chosen})
        if not chosen:
            rows.extend({"task": name, "arm": arm, "pair": [], "gen_id": None, "generation_missing": "fewer_than_three_eligible_supports"} for arm in ARMS)
            continue
        expected = [material[s] for s in usable]
        need(len({(r["objective"], r["normalized_prompt_sha256"]) for r in expected}) == 1, "Available Supports saw different objectives")
        plain = None
        for arm in ARMS:
            path = chosen[arm if arm in ("random", "coverage") else "candidate"]["pair"]
            packet = {"instruction": lib.wk.GEN + " " + inherited.COMMON, "input": inherited.task_spec(expected[0]["objective"]),
                      "support": [{**usable[v], "id": f"historical_{i}"} for i, v in enumerate(path, 1)]}
            if arm == "same_pair":
                plain = packet
            if arm == "candidate":
                need(packet == plain, "Same-pair context changed")
                packet = {**packet, "instruction": packet["instruction"] + " " + inherited.METHOD, "historical_evidence_index": chosen["index"]}
            rows.append({"task": name, "arm": arm, "pair": path, "gen_id": lib.makejob("gen", packet, []),
                         "generation_missing": None, "objective_sha256": expected[0]["normalized_prompt_sha256"]})
    need(len(rows) == 40, "Did not retain all generation positions")
    lib.save(HERE / "gen_index.json", rows)
    lib.save(HERE / "selection.json", selections)
    processing = HERE / "source_and_selection_costs.json"
    if not processing.exists():
        support_rows = support[2].values()
        lib.save(processing, {"selection_cpu_ns": elapsed, "support_roles_checked": sum(bool(r.get("packet")) for r in support_rows),
                             "support_trace_archive_bytes": sum(r["size"] for t in manifest["tasks"] for r in t["support"].values()),
                             "query_trace_archive_bytes": sum(r["size"] for t in manifest["tasks"] for r in t["queries"].values()),
                             "single_copy_public_object_bytes": sum(t["prompt"]["size"] for t in manifest["tasks"]),
                             "acquisition_note": "These are immutable source byte sizes. Lane acquisition receipts distinguish successful transfer from a fixed missing position. Each prompt can be acquired in independent role lanes."})
    lib.lock("design", [HERE / "registration.lock.json", HERE / "gen_index.json", HERE / "selection.json", processing, support[0], *lib.prepped("gen")])
    print("Frozen", len(rows), "generation positions and", len(ENGINE.documents("gen")), "unique requests", flush=True)


def generate():
    lib.verify("design")
    lib.wk.subprocess = inherited.StructuredRun()
    try:
        ENGINE.call_all("gen", 8)
    finally:
        lib.wk.subprocess = subprocess
    rows = []
    index = read(HERE / "gen_index.json")
    for row in index:
        output, failure = ENGINE.outcome("gen", row["gen_id"])
        rubric = sorted(output["criteria"], key=lambda x: x["endpoint"]) if output else None
        if rubric and any(len(x["rule"].split()) > 120 for x in rubric):
            rubric, failure = None, "rule_word_cap_exceeded"
        rows.append({**row, "rubric": rubric, "generation_missing": row["generation_missing"] or failure})
    lib.save(HERE / "rubrics.json", rows)
    lib.save(HERE / "gen_costs.json", lib.account("gen", [(r["arm"], r["gen_id"]) for r in index]))
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", HERE / "gen_costs.json", *ENGINE.stage_files("gen")])
    print("Frozen rubrics", sum(r["rubric"] is not None for r in rows), "/", len(rows), flush=True)


def prepare_scores():
    lib.verify("generation")
    manifest = registration()
    lanes = {name: read_material(name) for name in LANES}
    labels = [HERE / lane / "reference.lock.json" for lane in LANES]
    for path in labels:
        # Validate bytes only before scoring; this path never parses or uses reference states.
        files = verify_files(path, (path.parent, HERE, REPO), path.parent)
        need(path.parent / "reference.json" in files, "References not yet sealed")
    views = {}
    for task in manifest["tasks"]:
        title = task["task"]
        for position, lane in task["query_assignment"].items():
            views[title, position] = projected(lanes[lane], task, position)
    claim_instruction = inherited_claim_instruction()
    rows = []
    for row in read(HERE / "rubrics.json"):
        for position in QUERY:
            packet = views[row["task"], position]
            score = common = None
            if packet and row["rubric"]:
                need(row["objective_sha256"] == packet["normalized_prompt_sha256"], "Support and Query saw different instructions")
                context = {"instruction": lib.wk.JUDGE + " " + inherited.JUDGE_EXTRA + claim_instruction,
                           "input": inherited.task_spec(packet["objective"]), "queries": [{**packet["view"], "id": "current"}]}
                common = lib.key(context)
                score = lib.makejob("score", {**context, "rubric": row["rubric"]}, [])
            rows.append({"task": row["task"], "arm": row["arm"], "query": position, "score_id": score, "common_query_sha256": common,
                         "generation_missing": row["generation_missing"], "query_missing": packet is None})
    need(len(rows) == 80, "Did not retain all logical scoring requests")
    lib.save(HERE / "score_index.json", rows)
    lib.lock("evaluation_inputs", [HERE / "generation.lock.json", HERE / "score_index.json", *(x[0] for x in lanes.values()), *labels, *lib.prepped("score")])
    print("Frozen scoring", len(rows), "logical and", len(ENGINE.documents("score")), "unique", flush=True)


def score():
    lib.verify("evaluation_inputs")
    ENGINE.call_all("score", 8)
    positions, rows = read(HERE / "score_index.json"), []
    for row in positions:
        out, failure = ENGINE.outcome("score", row["score_id"])
        forecast = out["judgments"] if out else [{"endpoint": key, "state": None, "evidence": [], "reason": None} for key in ("C", "R")]
        missing = row["generation_missing"] or ("query_material_missing" if row["query_missing"] else failure)
        rows.extend({**row, **datum, "missing": missing, "report_proof_supplied": isinstance(out.get("report_claim_proof"), dict) if out else False} for datum in forecast)
    need(len(rows) == len({(r["task"], r["arm"], r["query"], r["endpoint"]) for r in rows}) == 160, "A frozen position was dropped")
    lib.save(HERE / "predictions.json", rows)
    lib.save(HERE / "score_costs.json", lib.account("score", [(r["arm"], r["score_id"]) for r in positions]))
    lib.lock("predictions", [HERE / "evaluation_inputs.lock.json", HERE / "predictions.json", HERE / "score_costs.json", *ENGINE.stage_files("score")])
    print("Predictions sealed", len(rows), "positions", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "generate", "all"))
    stage = parser.parse_args().stage
    activate()
    steps = [("design", prepare_generation)]
    if stage != "prepare":
        steps.append(("generation", generate))
    if stage == "all":
        steps.extend([("evaluation_inputs", prepare_scores), ("predictions", score)])
    for state, run in steps:
        if (HERE / f"{state}.lock.json").exists():
            lib.verify(state)
        else:
            run()
