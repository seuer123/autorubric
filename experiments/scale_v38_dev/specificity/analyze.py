"""Offline post-lock specificity analysis. Importing this module does not open evidence."""
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
COHORT = EXP / "scale_v6_dev/prospective"
OLD = EXP / "scale_v6_dev/validation"
REGISTRATION = (
    EXP / "scale_v37_dev/selection_capacity/specificity_registration.lock.json"
)
REGISTERED_DIGEST = "13e0314aef67c8a51b1ecde865f8e04fb7ac834536ac96c8d3f7c6bf9b9e9bf2"
REFERENCE_LOCK = COHORT / "reference_study/reference.lock.json"
REFERENCE = REFERENCE_LOCK.with_name("labels.json")
STAGES = ("plan", "generation", "scoring", "predictions")
NEW = ("same_plain", "swap_plain", "same_indexed", "swap_indexed")
BASELINES = ("coverage", "random")
ARMS = NEW + BASELINES
ENDPOINTS = ("C", "R")
PAIRS = (
    ("same_plain", "swap_plain"),
    ("same_indexed", "swap_indexed"),
    ("same_indexed", "same_plain"),
    ("same_indexed", "coverage"),
    ("same_plain", "coverage"),
    ("coverage", "random"),
)
STATES = {"violated", "satisfied", "unknown", "not_applicable"}
sys.path.insert(0, str(EXP / "scale_v3_dev"))
from compare import check_lock, evaluate, load, save, sha
from study_io import key as packet_key


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rows(document):
    return document["rows"] if isinstance(document, dict) else document


def one_per(items, identity, expected, context):
    out = {identity(r): r for r in items}
    require(
        len(out) == len(items) and set(out) == set(expected),
        f"Incomplete, unexpected or duplicated {context}",
    )
    return out


def require_bound(path, artifacts):
    name = str(path.resolve().relative_to(REPO))
    require(
        name in artifacts and artifacts[name] == sha(path),
        f"Unbound or changed artifact {name}",
    )


def locked_inputs():
    stage_paths = [HERE / f"{s}.lock.json" for s in STAGES]
    require(
        all(p.is_file() for p in stage_paths),
        "All four runtime locks must exist before unblinding",
    )
    # Validate the prediction envelope and runtime chain before opening either set of labels or forecasts.
    artifacts = {}
    for path in reversed(stage_paths):
        check_lock(path, REPO)
        for name, digest in load(path)["files"].items():
            require(
                artifacts.setdefault(name, digest) == digest,
                f"Conflicting stage binding {name}",
            )
    for p in [
        *stage_paths[:-1],
        HERE / "analyze.py",
        REGISTRATION,
        HERE / "gen_index.json",
        HERE / "score_index.json",
        HERE / "predictions.json",
        HERE / "costs.json",
    ]:
        require_bound(p, artifacts)
    require_bound(HERE / "predictions.json", load(stage_paths[-1])["files"])
    require(sha(REGISTRATION) == REGISTERED_DIGEST, "Changed v37 registration")
    check_lock(REGISTRATION, EXP)
    registration = load(REGISTRATION)
    require(set(registration["arms"]) == set(ARMS), "Unexpected registered arms")
    for p in (OLD / "predictions.lock.json", REFERENCE_LOCK):
        require(
            registration["files"].get(str(p.relative_to(EXP))) == sha(p),
            "Historical lock not registered",
        )
        check_lock(p, REPO)
    require_bound(REFERENCE, load(REFERENCE_LOCK)["files"])
    require_bound(
        OLD / "predictions.json", load(OLD / "predictions.lock.json")["files"]
    )
    return registration, stage_paths, artifacts


def planned_roles(registration):
    tasks = {r["task"]: r for r in registration["tasks"]}
    require(
        len(tasks) == 4 and len(registration["tasks"]) == 4,
        "Expected four registered targets",
    )
    donors = {}
    for link in registration["donors"]:
        a, b = link["tasks"]
        require(
            a != b
            and a not in donors
            and b not in donors
            and link["symmetric_pair_swap"],
            "Invalid donor pairing",
        )
        donors[a], donors[b] = b, a
    require(set(donors) == set(tasks), "Missing targets in donor pairs")
    materials = {}
    for t, r in tasks.items():
        require(len(r["reference_roles"]) == 2, "Expected exactly two Queries per task")
        for q in r["reference_roles"]:
            k = (t, q["blind_query_alias"])
            require(k not in materials, "Repeated Query")
            p = COHORT / q["path"]
            require(
                sha(p) == q["sha256"], "Query fingerprint differs from registration"
            )
            events = load(p)["query"]["events"]
            ids = [e["id"] for e in events]
            require(len(ids) == len(set(ids)), "Duplicate native Query event ID")
            materials[k] = {f"v{i:03}": eid for i, eid in enumerate(ids, 1)}
    require(len(materials) == 8, "Expected eight isolated Query executions")
    return tasks, donors, materials


def verify_generations(tasks, donors, index):
    # Historical arms have separate upstream bindings; only these four positions are new generations.
    items = [r for r in rows(index) if r["arm"] in NEW]
    active = one_per(
        items,
        lambda r: (r["task"], r["arm"]),
        [(t, a) for t in tasks for a in NEW],
        "generation slot",
    )
    require(
        all(r["arm"] in ARMS and r["task"] in tasks for r in rows(index)),
        "Unknown generation arm or task",
    )
    for (t, a), r in active.items():
        donor = donors[t] if a.startswith("swap_") else t
        pair = tasks[donor]["evidence_support"]
        require(len(set(pair)) == 2, "Invalid donor Support pair")
        require(
            r["donor_task"] == donor and list(r["trajectory_ids"]) == pair,
            "Incorrect actual Support provenance/order",
        )
    return active


def verify_predictions(tasks, donors, materials):
    gens = verify_generations(tasks, donors, load(HERE / "gen_index.json"))
    slots = one_per(
        rows(load(HERE / "score_index.json")),
        lambda r: (r["task"], r["query"], r["arm"]),
        [(*k, a) for k in materials for a in ARMS],
        "score slot",
    )
    expected = {(*k, e) for k in materials for e in ENDPOINTS}
    pred = one_per(
        rows(load(HERE / "predictions.json")),
        lambda r: ((r["task"], r["query"], r["endpoint"]), r["arm"]),
        [(k, a) for k in expected for a in ARMS],
        "forecast position",
    )
    archived = [
        r
        for r in rows(load(OLD / "predictions.json"))
        if (r["task"], r["query"], r["endpoint"]) in expected and r["arm"] in BASELINES
    ]
    old_pred = one_per(
        archived,
        lambda r: ((r["task"], r["query"], r["endpoint"]), r["arm"]),
        [(k, a) for k in expected for a in BASELINES],
        "registered historical forecast",
    )
    schema = (
        "state",
        "reason",
        "source_event_ids",
        "missing_reason",
        "gen_id",
        "score_id",
    )
    contexts = {}
    stats = {a: Counter() for a in ARMS}
    packet_stats = Counter()
    for (t, q, a), slot in slots.items():
        lookup = slot["event_lookup"]
        require(
            lookup == materials[t, q], "Query alias mapping differs from frozen source"
        )
        require("origin" in slot, "Missing score origin")
        if a in NEW:
            require(
                slot["gen_id"] == gens[t, a]["gen_id"],
                "Score bound to wrong generation",
            )
        common = slot["common_input_sha256"]
        require(
            isinstance(common, str) and len(common) == 64,
            "Bad shared-context fingerprint",
        )
        require(
            contexts.setdefault((t, q), common) == common,
            "Unequal scoring context within Query",
        )
        if slot["score_id"]:
            # An over-cap preflight can yield an ID without a runnable packet. Keep the position and missing reason.
            locs = [
                p
                for p in [
                    HERE / "score_inputs" / (slot["score_id"] + ".json"),
                    OLD / "score_inputs" / (slot["score_id"] + ".json"),
                ]
                if p.exists()
            ]
            if locs:
                packet = load(locs[0])
                require(
                    packet_key(packet) == slot["score_id"],
                    "Scoring packet address mismatch",
                )
                require(
                    packet_key({k: v for k, v in packet.items() if k != "rubric"})
                    == common,
                    "Scoring common hash mismatch",
                )
                views = packet["queries"]
                require(
                    len(views) == 1
                    and views[0]["id"] == "current"
                    and [v[0] for v in views[0]["events"]] == list(lookup),
                    "Score is not one isolated, inclusive Query",
                )
                packet_stats["payload_verified"] += 1
            else:
                packet_stats["no_stored_score_payload"] += 1
        else:
            packet_stats["no_score_id"] += 1
        for e in ENDPOINTS:
            k = (t, q, e)
            r = pred[k, a]
            require(
                r["gen_id"] == slot["gen_id"] and r["score_id"] == slot["score_id"],
                "Forecast source ID mismatch",
            )
            if a in BASELINES:
                require(
                    all(r[f] == old_pred[k, a][f] for f in schema),
                    "Historical control value changed",
                )
            ids = r["source_event_ids"]
            require(
                isinstance(ids, list) and set(ids) <= set(lookup.values()),
                "Citation outside registered Query",
            )
            if r["state"] is None:
                require(
                    bool(r["missing_reason"]) and not ids,
                    "Missing forecast lacks disposition or has fabricated citations",
                )
                stats[a]["technical_missing"] += 1
            else:
                require(
                    r["state"] in STATES
                    and r["missing_reason"] is None
                    and slot["score_id"]
                    and isinstance(r["reason"], str)
                    and r["reason"].strip(),
                    "Malformed completed forecast",
                )
                require(bool(locs), "Completed prediction lacks a source score packet")
                stats[a]["completed"] += 1
                stats[a]["completed_with_citations"] += bool(ids)
                stats[a]["citation_occurrences"] += len(ids)
    return pred, expected, stats, packet_stats


def report():
    registration, stages, artifacts = locked_inputs()
    tasks, donors, materials = planned_roles(registration)
    pred, expected, stats, packet_stats = verify_predictions(tasks, donors, materials)
    refs = [r for r in rows(load(REFERENCE)) if r["task"] in tasks]
    reference = one_per(
        refs,
        lambda r: (r["task"], r["query"], r["endpoint"]),
        expected,
        "independent reference cell",
    )
    states = {k: r["state"] for k, r in reference.items()}
    require(
        all(v in STATES or v is None for v in states.values()),
        "Unrecognized reference state",
    )
    summaries = {}
    for label in ("all", "C", "R"):
        frame = {k: v for k, v in states.items() if label == "all" or k[2] == label}
        summaries[label] = evaluate(
            pred, frame, ARMS, PAIRS, "v38-specificity-" + label
        )
    changed = []
    promotions = {}
    for a, b in PAIRS:
        for k, truth in sorted(states.items()):
            left, right = pred[k, a], pred[k, b]
            if left["state"] == right["state"]:
                continue

            def item(row):
                return {
                    f: row[f]
                    for f in ("state", "reason", "source_event_ids", "missing_reason")
                }

            changed.append(
                {
                    "task": k[0],
                    "query": k[1],
                    "endpoint": k[2],
                    "comparison": [a, b],
                    "reference": truth,
                    "reference_resolution": reference[k].get("resolution"),
                    "first": item(left),
                    "second": item(right),
                }
            )
    for arm in ARMS:
        promotions[arm] = dict(
            Counter(
                "missing" if pred[k, arm]["state"] is None else pred[k, arm]["state"]
                for k, v in states.items()
                if v == "unknown"
            )
        )
    cost = load(HERE / "costs.json")
    require(
        "gen" in cost and "score" in cost, "Missing generation or scoring cost ledger"
    )
    output = {
        "scope": "Four preselected development tasks. Whole-pair donor arms are controls for specificity only.",
        "planned": {
            "tasks": 4,
            "queries": 8,
            "reference_cells": 16,
            "logical_generation_positions_new": 16,
            "logical_score_slots_new": 32,
            "logical_score_slots_all": 48,
            "forecast_cells_all": 96,
        },
        "source_registration_sha256": REGISTERED_DIGEST,
        "reference_states": dict(Counter(str(v) for v in states.values())),
        "reference_cells": [
            {
                **dict(zip(("task", "query", "endpoint"), k)),
                "state": r["state"],
                "resolution": r.get("resolution"),
            }
            for k, r in sorted(reference.items())
        ],
        "metrics": summaries,
        "contrasts_with_changed_states": changed,
        "unknown_reference_predictions": promotions,
        "evidence_address_counts": {a: dict(v) for a, v in stats.items()},
        "score_packet_checks": dict(packet_stats),
        "costs": cost,
        "limits": [
            "Only four selected tasks with known historical exposure and two symmetric donor pairs. The randomized-control interpretation does not extend to a population of tasks.",
            "Unresolved references are retained. A missing or unknown prediction on a known violation is a miss. A false penalty requires predicted violated on reference satisfied or not_applicable.",
            "Evidence IDs are checked against the fully isolated Query. Existence and overlap of citations alone do not establish semantic support or correct rationale. Same-state reasoning changes are not binary wins.",
            "Controls coverage and random are archived outputs, not contemporaneous reruns. These task-level rates and intervals are descriptive; symmetric donor pairings also couple tasks.",
        ],
    }
    save(HERE / "comparison.json", output)
    bindings = [
        HERE / "analyze.py",
        HERE / "comparison.json",
        REGISTRATION,
        REFERENCE_LOCK,
        REFERENCE,
        OLD / "predictions.lock.json",
        *stages,
        HERE / "gen_index.json",
        HERE / "score_index.json",
        HERE / "predictions.json",
        HERE / "costs.json",
        EXP / "scale_v3_dev/compare.py",
        EXP / "scale_v1/paired_analysis.py",
    ]
    save(
        HERE / "comparison.lock.json",
        {"files": {str(p.relative_to(REPO)): sha(p) for p in bindings}},
    )
    check_lock(HERE / "comparison.lock.json", REPO)
    print(
        "Verified 4 targets, 8 isolated Queries, 96 forecasts, 16 reference cells; comparison sealed."
    )


if __name__ == "__main__":
    report()
