"""Pin the other published new-airline archives and project only admission metadata."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
BASE = EXP / "scale_v14_dev/goalshift_admission"
sys.path[:0] = [str(BASE), str(EXP / "scale_v2_dev/source_expansion")]

from catalog import digest, scene
from fetch import SIM, pinned_file, save, sha
from project_json import Document

ARCHIVES = (
    "airline_qwen25_14b.json",
    "airlines_4o_new_cnew.json",
    "neurips/airline_gemini_flash_25_new.json",
    "neurips/airline_qwen25_14b_new_set.json",
    "neurips/airline_sonnet_37_new.json",
    "neurips/airlines_4o_new.json",
)


def decode(document, span):
    start, end = span
    return json.loads(document.raw[start:end])


def task_metadata(document, span):
    task = document.fields(span[0])
    user = document.fields(task["user_scenario"][0])
    return {
        "id": document.scalar(task["id"]),
        "initial_state": decode(document, task["initial_state"]),
        "user_scenario": {k: decode(document, user[k]) for k in ("instructions", "goal_shifts", "persona") if k in user},
    }


def audit(cache, online=False):
    sources = BASE / "source_manifest.json"
    base_manifest = json.loads(sources.read_bytes())
    tree_bytes = (cache / "source_tree.json").read_bytes()
    assert sha(tree_bytes) == base_manifest["tree_sha256"]
    tree = json.loads(tree_bytes)
    assert tree["sha"] == base_manifest["revision"] and not tree["truncated"]
    blobs = {x["path"]: x for x in tree["tree"] if x["type"] == "blob"}
    paths = [SIM + archive for archive in ARCHIVES]
    assert sum(blobs[p]["size"] for p in paths) <= 50_000_000
    with ThreadPoolExecutor(max_workers=4) as jobs:
        pinned = list(jobs.map(lambda p: pinned_file(blobs[p], cache, online), paths))

    catalog = json.loads((BASE / "catalog.json").read_bytes())
    fixed = json.loads((BASE / "shortlist.json").read_bytes())
    pinned_task_defs = next(x for x in base_manifest["files"] if x["path"].endswith("/airline/tasks_new.json"))
    task_raw = (cache / pinned_task_defs["path"]).read_bytes()
    assert sha(task_raw) == pinned_task_defs["sha256"]
    document = Document(task_raw)
    wanted = {}
    for span in document.array((0, len(task_raw))):
        task = task_metadata(document, span)
        wanted[task["id"]] = scene(task, False)
    assert len(wanted) == 125

    base_policies = {x["policy_sha256"] for x in catalog["by_archive"] if x["domain"] == "airline"}
    assert len(base_policies) == 1
    admitted = {x["task"]: x for x in catalog["eligible_structural_candidates"] if x["domain"] == "airline"}
    development = {x["task"] for x in fixed["tasks"]}
    rows = []
    matches = defaultdict(list)
    for source in pinned:
        path = source["path"]
        raw = (cache / path).read_bytes()
        doc = Document(raw)
        root = doc.fields()
        info = doc.fields(root["info"][0])
        environment = decode(doc, info["environment_info"])
        policy = digest(environment["policy"])
        agent = doc.scalar(doc.fields(info["agent_info"][0])["llm"])
        user_model = doc.scalar(doc.fields(info["user_info"][0])["llm"])
        commit = doc.scalar(info["git_commit"])
        tasks = {t["id"]: t for t in (task_metadata(doc, span) for span in doc.array(root["tasks"]))}
        matching_task_ids = {k for k, t in tasks.items() if k in wanted and scene(t, False) == wanted[k]}
        counts = Counter()
        observed = set()
        for position, span in enumerate(doc.array(root["simulations"])):
            episode = doc.fields(span[0])
            task = doc.scalar(episode["task_id"])
            record = doc.scalar(episode["id"])
            counts["episodes"] += 1
            if task not in matching_task_ids:
                continue
            counts["episodes_matching_declared_new_scene"] += 1
            if doc.scalar(episode["termination_reason"]) != "user_stop":
                continue
            observed.add(task)
            counts["terminal_matching_scene"] += 1
            if policy not in base_policies:
                continue
            counts["terminal_matching_scene_and_policy"] += 1
            if task not in development:
                continue
            ticket = {"archive": path, "position": position, "record_id": record, "task": task,
                      "model": agent, "user_model": user_model, "runtime_git_commit": commit,
                      "embedded_persona_scene_matches": scene(tasks[task], True) == admitted[task]["model_heldout_query"]["scene_sha256"]}
            matches[task].append(ticket)
        rows.append({**source, "model": agent, "user_model": user_model, "domain": environment["domain_name"],
                     "runtime_git_commit": commit, "policy_sha256": policy, "matches_baseline_policy": policy in base_policies,
                     "matching_declared_new_scene_ids": len(matching_task_ids), "observed_terminal_matching_scene_ids": len(observed),
                     "counts": dict(counts)})
        print(path, dict(counts), "same policy", policy in base_policies, flush=True)

    result = {"source_manifest_sha256": sha(sources.read_bytes()), "scope": "Only task identity, termination and source configuration fields decoded. No episode messages, evaluation or rewards decoded. Candidate rows retained only for the six prior development tasks. Archive IDs are not necessarily disjoint trials.",
              "archives": rows, "same_scene_and_policy_terminal_in_open_development": dict(matches)}
    save(HERE / "archive_inventory.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--fetch", action="store_true")
    options = parser.parse_args()
    audit(options.cache, options.fetch)
