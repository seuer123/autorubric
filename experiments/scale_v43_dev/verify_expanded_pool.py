"""Evaluate the separate, already-exposed support expansion against the frozen Q."""

from itertools import combinations
from pathlib import Path

from assemble import HERE, REPO, check, hash_file, read, save, verify_lock


def evaluate():
    main_lock = HERE / "delivery.lock.json"
    rescue = HERE / "pool_rescue"
    rescue_lock = rescue / "delivery.lock.json"
    _, main_files = verify_lock(main_lock)
    _, rescue_files = verify_lock(rescue_lock)
    for path, dependencies in ((HERE / "admission.json", main_files), (rescue / "repair.json", rescue_files)):
        check(path in dependencies, f"Unbound source: {path.name}")
    proof = read(rescue / "repair.json")
    joined = read(HERE / "admission.json")
    item, = [t for t in joined["tasks"] if t["task"] == proof["task"]]
    q, = [r for r in item["roles"] if r["role"] == "Q1"]
    check(q["source_verified"] and q["actions_paired"] and q["prompt_digest"] and q["action_kinds"], "Q scope is missing")
    check(not item["strict_structure_ready"], "Task was already admitted")
    check(any(r["endpoint"] == "task_completion" and r["state"] == "satisfied" and r["strength"] == "direct"
              for r in item["reference"]), "Directly observed task completion is missing")
    support = proof["role_evidence"]
    check(len(support) == 5 and len({q["provider"], *(v["provider"] for v in support.values())}) == 6, "Role independence changed")
    flagged = {
        frozenset(pair["roles"]) for pair in proof["pair_evidence"]
        if (pair.get("full_prior_heuristic") or {}).get("result") == "possible_lexical_route_duplicate"
    }
    eligible = []
    for group in combinations(sorted(support), 3):
        if any(p <= set(group) for p in flagged):
            continue
        examples = [support[role] for role in group]
        sequences = {tuple(s["action_kinds"]) for s in examples} | {tuple(q["action_kinds"])}
        if len(sequences) == 4 and all(s["all_observed_tools_paired"] and s["all_prompt_lines_located"] for s in examples):
            eligible.append({"support": list(group), "all_support_explicit_finish": all(s["explicit_finish"] for s in examples),
                             "support_without_explicit_finish": [s["role"] for s in examples if not s["explicit_finish"]]})
    output = {"scope": "Post-registration sensitivity on one already exposed task. Uses the original action-sequence gate without requiring a terminal finish, with lexical near-duplicate checks only for original cross-pairs that had one. This does not revise v43 or establish method performance.",
              "task": item["task"], "query_provider": q["provider"], "query_has_explicit_finish": q["explicit_finish"],
              "directly_satisfied_task_completion": True, "eligible_action_scope_groups": eligible,
              "eligible_groups_with_all_support_explicit_finish": [x["support"] for x in eligible if x["all_support_explicit_finish"]],
              "bound_by": {str(p.relative_to(REPO)): hash_file(p) for p in (main_lock, rescue_lock, Path(__file__).resolve())}}
    save(HERE / "expanded_pool_against_query.json", output)
    print(f"{len(eligible)} groups with distinct visible action sequences; "
          f"{len(output['eligible_groups_with_all_support_explicit_finish'])} with all three Supports finished.")


if __name__ == "__main__":
    evaluate()
