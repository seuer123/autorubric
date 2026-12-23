"""Verify new trials and compare fixed selectors on the six open development tasks."""

from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import argparse
import json
import random
import sys
import time

from extra_sources import BASE, EXP, HERE, decode
sys.path.insert(0, str(BASE / "support_check"))

from catalog import digest, visible
from fetch import save, sha
from project_json import Document
from replay import match, project
from runtime import FILES
from select_pairs import describe

ENV_FILES = (*[path for path in FILES if not path.endswith("db_old.json")],
             "data/tau2/domains/airline/db.json", "src/tau2/domains/airline/utils.py")


def runtime(cache, commit):
    receipt = json.loads((cache / "runtime_trees" / (commit + ".json")).read_bytes())
    tree = receipt["tree"]
    assert receipt["status"] == "available" and not tree["truncated"]
    index = {row["path"]: row["sha"] for row in tree["tree"] if row["type"] == "blob"}
    return {path: index.get(path) for path in ENV_FILES}


def parse_candidates(cache, files, role_rows):
    s_by_task = defaultdict(list)
    for path, tickets in role_rows.items():
        raw = (cache / path).read_bytes()
        assert sha(raw) == files[path]["sha256"]
        doc = Document(raw)
        position_map = {r["position"]: r for r in tickets}
        assert len(position_map) == len(tickets)
        for position, span in enumerate(doc.array(doc.fields()["simulations"])):
            if position not in position_map:
                continue
            ticket = position_map[position]
            row = doc.fields(span[0])
            messages = decode(doc, row["messages"])
            events, issues = visible(messages)
            if issues:
                s_by_task[ticket["task"]].append((ticket, None, dict(issues)))
                continue
            ident = {**ticket, "trial": doc.scalar(row["trial"]), "visible_sha256": digest(events)}
            if "prior_visible_sha256" in ticket:
                assert ident["visible_sha256"] == ticket["prior_visible_sha256"]
            events, certificates, counts = project(doc, span, ident, ticket["task"])
            s_by_task[ticket["task"]].append((ident, events, (certificates, counts)))
    return s_by_task


def analyze(cache):
    started = time.process_time_ns()
    source_manifest = BASE / "source_manifest.json"
    shortlist_path = BASE / "shortlist.json"
    inventory_path = HERE / "archive_inventory.json"
    inventory = json.loads(inventory_path.read_bytes())
    assert inventory["source_manifest_sha256"] == sha(source_manifest.read_bytes())
    files = {r["path"]: r for r in [*json.loads(source_manifest.read_bytes())["files"], *inventory["archives"]]}
    shortlist = json.loads(shortlist_path.read_bytes())
    by_file = defaultdict(list)
    baselines = {}
    filters = Counter()
    env_material = {}
    for item in shortlist["tasks"]:
        task = item["task"]
        q = item["model_heldout_query"]
        env0 = runtime(cache, q["runtime_git_commit"])
        assert all(env0.values())
        env_material[q["runtime_git_commit"]] = env0
        baselines[task] = [*item["model_heldout_pool"]]
        for i, support in enumerate(item["model_heldout_pool"], 1):
            env = runtime(cache, support["runtime_git_commit"])
            assert env == env0
            env_material[support["runtime_git_commit"]] = env
            by_file[support["file"]].append({**support, "task": task, "archive": support["file"], "model": support["agent"],
                                               "baseline_slot": i, "prior_visible_sha256": support["visible_sha256"]})
        for ticket in inventory["same_scene_and_policy_terminal_in_open_development"].get(task, []):
            filters["terminal_raw_same_scene_and_policy"] += 1
            if ticket["model"] == q["agent"] or ticket["user_model"] == q["user_model"]:
                filters["heldout_model"] += 1
                continue
            if not ticket["embedded_persona_scene_matches"]:
                filters["persona_mismatch"] += 1
                continue
            env = runtime(cache, ticket["runtime_git_commit"])
            env_material[ticket["runtime_git_commit"]] = env
            if env != env0:
                filters["environment_object_mismatch"] += 1
                continue
            by_file[ticket["archive"]].append(ticket)

    episodes = parse_candidates(cache, files, by_file)
    results = []
    for task, rows in sorted(episodes.items()):
        histories = {}
        seen = set()
        for ident, events, data in sorted(rows, key=lambda row: (row[0].get("baseline_slot", 999), row[0]["archive"], row[0]["position"])):
            if events is None:
                filters["invalid_visible_episode"] += 1
                continue
            text_sha = ident["visible_sha256"]
            if text_sha in seen:
                filters["duplicate_visible_episode"] += 1
                continue
            seen.add(text_sha)
            slot = f"S{len(histories)+1:02d}"
            certs, counts = data
            histories[slot] = (ident, {"trajectory_id": slot, "events": events}, certs, counts)
        assert [histories[f"S{i:02d}"][0]["visible_sha256"] for i in (1, 2, 3)] == [s["visible_sha256"] for s in baselines[task]]

        options = []
        sids = sorted(histories)
        features = {slot: describe(history[1])[0] for slot, history in histories.items()}
        all_singleton_targets = set().union(*(match(x[2], x[2]) for x in histories.values()))
        for a, b in combinations(sids, 2):
            r1, _, ev1, _ = histories[a]
            r2, _, ev2, _ = histories[b]
            if r1["model"] == r2["model"]:
                continue
            targets = match(ev1, ev2)
            exclusive = targets - match(ev1, ev1) - match(ev2, ev2)
            options.append({"pair": [a, b], "matched": sorted(targets), "exclusive": sorted(exclusive),
                            "unavailable_in_any_singleton": sorted(targets - all_singleton_targets),
                            "coverage_features": len(features[a] | features[b]),
                            "rank": [len(targets), len(exclusive)]})
        # Exhaustive maximum union is a stronger counterpart to the old greedy
        # coverage selector when the two examples must be from distinct models.
        coverage = max(options, key=lambda row: row["coverage_features"])
        seed = int(sha(("v15-supported-pair:" + task).encode())[:8], 16)
        random_pair = random.Random(seed).choice(options)
        best = max(options, key=lambda r: r["rank"])
        candidate = best if best["rank"] > coverage["rank"] else coverage
        public_pool = {}
        for slot, (ident, _, certs, counts) in histories.items():
            public_pool[slot] = {"source": ident, "certificates": certs, "counts": counts}
        results.append({"task": task, "pool": public_pool, "pair_count": len(options),
                        "coverage": coverage, "random": random_pair, "candidate": candidate,
                        "changed": candidate["pair"] != coverage["pair"],
                        "tasks_with_any_strict_contrast": bool(best["rank"][0]), "pairs": options})

    summary = {"tasks": len(results), "eligible_support_total": sum(len(x["pool"]) for x in results),
               "tasks_with_strict_contrast": sum(x["tasks_with_any_strict_contrast"] for x in results),
               "valid_cross_model_pairs": sum(x["pair_count"] for x in results),
               "changed_selection": sum(x["changed"] for x in results),
               "candidate_exclusive_total": sum(len(x["candidate"]["exclusive"]) for x in results),
               "query_messages_accessed": 0, "reserve_messages_accessed": 0,
               "filter_counts": dict(filters)}
    save(HERE / "expanded_support.json", {"shortlist_sha256": sha(shortlist_path.read_bytes()),
         "archive_inventory_sha256": sha(inventory_path.read_bytes()), "source_mechanical_certificate_sha256": sha((BASE / "support_check/replay.py").read_bytes()),
         "environment_object_hashes_by_commit": env_material, "summary": summary, "tasks": results,
         "scope": "Audit only. Same-object receipts and prior reads required by v14. Alternate trials may share seeds or simulators. No gain inferred and no model requests made."})
    print(summary, "selection_and_replay_cpu_ms", (time.process_time_ns()-started)//1_000_000, flush=True)
    print([(x["task"], len(x["pool"]), x["coverage"]["rank"], x["candidate"]["rank"], x["changed"]) for x in results], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    analyze(parser.parse_args().cache)
