"""Register a matched Support-source control without reading evaluation bodies."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
DATA = EXPERIMENTS / "scale_v6_dev" / "prospective"
BASELINE = EXPERIMENTS / "scale_v6_dev" / "validation"


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def distance(x, y):
    return sum(abs(x[k] - y[k]) for k in x.keys() | y.keys())


def register():
    capacity = HERE / "audit.json"
    capacity_lock = HERE / "delivery.lock.json"
    assert digest(capacity) == load(capacity_lock)["files"][str(capacity.relative_to(EXPERIMENTS))]
    chosen = sorted((r for r in load(capacity)["rows"] if r["cohort"] == "development_v6"
                     and r["cross_model_strict_improvement"]), key=lambda r: r["source_task"])
    assert len(chosen) == 4
    profiles = []
    records = []
    inputs = [Path(__file__), capacity_lock, DATA / "materials.lock.json", DATA / "role_index.json",
              BASELINE / "predictions.lock.json", DATA / "reference_study" / "reference.lock.json"]
    roles = {r["task_alias"]: r for r in load(DATA / "role_index.json")["tasks"]}
    policy_keys = set()
    for r in chosen:
        task = r["task"]
        location = DATA / "generation" / f"{task}.json"
        assert digest(location) == r["packet_sha256"]
        public = load(location)
        policy_keys.add(json.dumps([public["policy"], public["endpoints"]], sort_keys=True))
        pair = r["cross_model_best"]["pair"]
        selected = [trace for trace in public["support_pool"] if trace["trajectory_id"] in pair]
        profiles.append(Counter(event["tool"] for trace in selected for event in trace["events"]
                                if event["role"] == "assistant" and event.get("tool") not in (None, "think")))
        row = roles[task]
        assert len(row["reference"]) == 2 and profiles[-1]["cancel_reservation"] > 0
        records.append({"task": task, "source_task": r["source_task"], "coverage_support": r["coverage"],
                        "evidence_support": pair, "reference_roles": row["reference"],
                        "preparation_tool_counts": profiles[-1]})
        inputs.append(location)
    assert len(policy_keys) == 1
    matchings = (((0, 1), (2, 3)), ((0, 2), (1, 3)), ((0, 3), (1, 2)))
    matching = min(matchings, key=lambda pairs: (sum(distance(profiles[a], profiles[b]) for a, b in pairs), pairs))
    swaps = []
    for a, b in matching:
        swaps.append({"tasks": [records[a]["task"], records[b]["task"]],
                      "source_tasks": [records[a]["source_task"], records[b]["source_task"]],
                      "symmetric_pair_swap": True, "tool_inventory_distance": distance(profiles[a], profiles[b])})
    plan = {
        "scope": "Four known development tasks with strictly better cross-model branch evidence. Tests whether same-task pairing contributes information over closely matched but deliberately mismatched Support, not a confirmatory effect estimate.",
        "assignment": "Minimize total absolute difference of per-tool invocation counts across two symmetric whole-pair swaps. Equal policy and endpoint text is required. Trial pairing reads no independent evaluation bodies or labels.",
        "arms": {
            "coverage": "Frozen strong coverage result and historical costs, with target task and independent evaluation unchanged.",
            "random": "Frozen secondary historical comparator, with target task and independent evaluation unchanged.",
            "same_plain": "Use the exact strong generic prompt with the two candidate histories from the target task.",
            "swap_plain": "Replace only the two Support histories with the paired donor histories. Use the target objective, policy and endpoint text.",
            "same_indexed": "Same two target histories as same_plain. Add only the validated clause and two raw evidence addresses to generation, with the same rule length cap.",
            "swap_indexed": "Same donor histories as swap_plain. Use the donor pair's validated addresses and exactly the same format as same_indexed. Preserve target policy, goal, scoring prompt and evaluation materials."
        },
        "limits": {"new_generations_max": 16, "new_grading_attempt_slots_before_retries": 32,
                   "utf8_bytes_per_request_max": 160000, "words_per_endpoint_max": 120, "tries_max": 2},
        "analysis": "Freeze compiled packets and outputs before reference join. Main diagnostic contrasts same_plain vs swap_plain and same_indexed vs swap_indexed with identical independent evaluation. Compare same_indexed vs same_plain on the same pair and report strong coverage as the unchanged development baseline. Report all planned positions, definite violations, nonviolations, unknowns, missing, paired task differences, evidence address validity and consumption. Donor arms are negative controls and are never treated as goal-compliant methods. No expansion or substitution driven by outcomes.",
        "tasks": records, "donors": swaps,
        "files": {str(p.relative_to(EXPERIMENTS)): digest(p) for p in inputs}
    }
    path = HERE / "specificity_registration.lock.json"
    content = json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if path.exists() and path.read_text() != content:
        raise ValueError(f"Registration differs: {path}")
    if not path.exists():
        path.write_text(content)
    print("Frozen", len(records), "target tasks with two symmetric donor pairs", digest(path))


if __name__ == "__main__":
    register()
