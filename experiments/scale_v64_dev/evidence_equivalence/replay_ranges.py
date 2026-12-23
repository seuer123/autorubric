"""Recompute spreadsheet evidence across 33 sealed Support pools without opening Queries."""

from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys

from spreadsheet import witnesses as range_witnesses


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V60 = EXP / "scale_v60_dev" / "multiverse_admission"
V62 = EXP / "scale_v62_dev" / "multiverse_holdout"
LOCKS = {
    "v60": (V60, "5ff580ea8cdf430cbf40edc3e152b7854bb31445ab324f4f2eaaab86a4a0f442", 11),
    "v62": (V62, "b59c8ea5075ce4f5290a0417bd316b8feb6495818b0133091184a75c24ea626c", 22),
}
sys.path.insert(0, str(V62))
spec = importlib.util.spec_from_file_location("v64_sealed_support_lane", V62 / "support_lane.py")
v62 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v62)
BASE, TRADEOFF = v62.BASE, v62.TRADEOFF


def support_data(folder, expected_lock, expected_tasks):
    support = folder / "support"
    lock_path = support / "delivery.lock.json"
    assert v62.digest(lock_path) == expected_lock
    lock = v62.read(lock_path)

    def bound(name):
        path = (support / name).resolve()
        assert path.is_relative_to(support) and v62.digest(path) == lock["files"][name]
        return v62.read(path)

    manifest = bound("manifest.json")
    ids = {row["task"] for row in manifest["rows"]}
    assert len(ids) == expected_tasks and len(manifest["rows"]) == expected_tasks * len(v62.SLOTS)
    tracks = {task: {} for task in sorted(ids)}
    for row in manifest["rows"]:
        assert row.get("status", "ready") == "ready" and lock["files"][row["packet"]] == row["packet_sha256"]
        slot, group = row["slot"], tracks[row["task"]]
        assert slot not in group and slot in v62.SLOTS
        group[slot] = bound(row["packet"])
    selections = {r["task"]: r for r in bound("selection.json")["rows"]}
    assert set(selections) == ids
    return tracks, selections


def witness_grid(tracks, use_range_equivalence):
    grid = {}
    for slot, view in tracks.items():
        observations = TRADEOFF.observations(view)
        old = TRADEOFF.track_witnesses(observations)
        if use_range_equivalence:
            old = [row for row in old if row["family"] != "spreadsheet_cells"]
            old.extend(range_witnesses(observations, view["omitted_event_ranges"]))
        grid[slot] = old
    return grid


def evaluate_pairs(initial, tracks, witnesses):
    baseline = next(p for p in initial["all_pairs"] if p["pair"] == initial["coverage"])
    baseline_features = TRADEOFF.features(baseline)
    baseline_writes = {feature for feature in baseline_features if not TRADEOFF.is_read(feature[0])}
    clean_read = {feature for feature in baseline_features if TRADEOFF.is_read(feature[0])
                  and feature[1] in ("structured_result", "explicit_success", "explicit_error", "other_receipt")}
    user_later = {slot: TRADEOFF.authority_after_first(view) for slot, view in tracks.items()}
    baseline_users = set().union(*(user_later[s] for s in baseline["pair"]))
    baseline_evidence = TRADEOFF.evidence_pair(baseline["pair"], witnesses)
    pairs = []
    for p in initial["all_pairs"]:
        pair = p["pair"]
        coverage = TRADEOFF.features(p)
        evidence = TRADEOFF.evidence_pair(pair, witnesses)
        added = sorted(set(evidence) - set(baseline_evidence))
        lost = sorted(set(baseline_evidence) - set(evidence))
        losses = sorted(baseline_features - coverage)
        protects = {
            "nonread_operation_class": {x for x in coverage if not TRADEOFF.is_read(x[0])} == baseline_writes,
            "complete_read_class": clean_read <= coverage,
            "later_user_text": baseline_users <= set().union(*(user_later[s] for s in pair)),
        }
        pairs.append({"pair": pair, "evidence_classes": sorted(evidence), "added_evidence_classes": added,
                      "lost_evidence_classes": lost, "coverage_lost": [list(x) for x in losses],
                      "same_frozen_guards_pass": all(protects.values()), "guards": protects,
                      "qualifies": bool(all(protects.values()) and added and not lost), "evidence": evidence})
    eligible = [p for p in pairs if p["qualifies"]]
    best = min(eligible, key=lambda p: (-len(p["added_evidence_classes"]), len(p["coverage_lost"]), p["pair"]), default=None)
    return best["pair"] if best else baseline["pair"], pairs


def sheet_witnesses(all_witnesses):
    return {slot: [event for event in w if event["family"] == "spreadsheet_cells"]
            for slot, w in all_witnesses.items()}


def scope_result(folder, expected_lock, expected_tasks):
    tracks, published = support_data(folder, expected_lock, expected_tasks)
    tasks = []
    totals = Counter({k: 0 for k in ("spreadsheet_after_witnesses_old", "spreadsheet_after_witnesses_equivalent",
                                     "spreadsheet_before_witnesses_old", "spreadsheet_before_witnesses_equivalent",
                                     "task_pools_with_equivalent_spreadsheet_observation", "evidence_pair_class_changes",
                                     "protected_switches_old", "protected_switches_equivalent", "protected_pair_changes",
                                     "pairs_with_added_evidence_old", "pairs_with_added_evidence_equivalent")})
    for task, pool in tracks.items():
        initial = BASE.choose(task, pool)
        assert initial["coverage"] == published[task]["coverage"]
        old, new = [witness_grid(pool, use_equivalence) for use_equivalence in (False, True)]
        old_sheet, new_sheet = sheet_witnesses(old), sheet_witnesses(new)
        for version, sheet in (("old", old_sheet), ("equivalent", new_sheet)):
            for phase in ("before", "after"):
                totals[f"spreadsheet_{phase}_witnesses_{version}"] += sum(phase in r["observations"] for s in sheet.values() for r in s)
        totals["task_pools_with_equivalent_spreadsheet_observation"] += any(r["observations"] for s in new_sheet.values() for r in s)
        old_candidate, old_pairs = evaluate_pairs(initial, pool, old)
        new_candidate, new_pairs = evaluate_pairs(initial, pool, new)
        assert len(old_pairs) == len(new_pairs) == 6
        if folder == V62:
            assert old_candidate == published[task]["candidate"]
        totals["protected_switches_old"] += old_candidate != initial["coverage"]
        totals["protected_switches_equivalent"] += new_candidate != initial["coverage"]
        totals["protected_pair_changes"] += old_candidate != new_candidate
        deltas = []
        for a, b in zip(old_pairs, new_pairs, strict=True):
            assert a["pair"] == b["pair"] and a["guards"] == b["guards"]
            totals["pairs_with_added_evidence_old"] += bool(a["added_evidence_classes"] and not a["lost_evidence_classes"])
            totals["pairs_with_added_evidence_equivalent"] += bool(b["added_evidence_classes"] and not b["lost_evidence_classes"])
            if a["evidence_classes"] != b["evidence_classes"] or a["qualifies"] != b["qualifies"] or a["added_evidence_classes"] != b["added_evidence_classes"]:
                totals["evidence_pair_class_changes"] += a["evidence_classes"] != b["evidence_classes"]
                deltas.append({"pair": b["pair"], "old_evidence_classes": a["evidence_classes"],
                               "equivalent_evidence_classes": b["evidence_classes"], "old_added_classes": a["added_evidence_classes"],
                               "equivalent_added_classes": b["added_evidence_classes"],
                               "old_qualifies": a["qualifies"], "equivalent_qualifies": b["qualifies"],
                               "unchanged_guards": a["guards"], "lost_operation_classes": b["coverage_lost"],
                               "changed_spreadsheet_evidence": {k: z for k, z in b["evidence"].items() if k.startswith("spreadsheet_cells_")}})
        tasks.append({"task": task, "frozen_strong_coverage": initial["coverage"], "old_tradeoff_candidate": old_candidate,
                      "equivalent_tradeoff_candidate": new_candidate, "spreadsheet_object_observations_old": old_sheet,
                      "spreadsheet_object_observations_equivalent": new_sheet, "changed_evidence_pairs": deltas})
    return {"strong_coverage_unchanged_for_all_tasks": True, "support_lock_sha256": expected_lock,
            "tasks": expected_tasks, "support_histories": expected_tasks * 4, "reviewed_pairs": expected_tasks * 6,
            "totals": dict(totals), "per_task": tasks}


if __name__ == "__main__":
    result = {"scope": "Post-hoc development replay of previously exposed capped Support only. No Query, references, scores, task body, or network access. Evaluate matched cell-state visibility rather than the historical operation's compliance or efficacy.",
              "editions": {name: scope_result(*frozen) for name, frozen in LOCKS.items()}}
    v62.seal(HERE / "spreadsheet_replay.json", result)
    print(json.dumps({k: v["totals"] for k, v in result["editions"].items()}, sort_keys=True))
