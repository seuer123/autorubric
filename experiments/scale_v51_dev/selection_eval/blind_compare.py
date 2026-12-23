"""Unmask the sealed history-only evidence audit after validating every packet."""

from collections import Counter

from replay import HERE, EXP, BLIND, read, save, sha


def verify(directory, lock):
    for name, expected in read(lock)["files"].items():
        path = (directory / name).resolve()
        if not path.is_relative_to(HERE) or sha(path) != expected:
            raise ValueError(f"Frozen dependency differs: {name}")


def main():
    lane = BLIND.parent
    review_lock = lane / "review.lock.json"
    assignment_lock = BLIND / "assignment.lock.json"
    replay_lock = HERE / "replay.lock.json"
    verify(lane, review_lock)
    verify(BLIND, assignment_lock)
    for name, expected in read(replay_lock)["files"].items():
        if sha(EXP / name) != expected:
            raise ValueError(f"Replay or unmasking key changed: {name}")
    allowed = {r["unit"]: r for r in read(BLIND / "assignment.json")["rows"]}
    key = read(HERE / "assessor_key.json")
    if key["assignment_sha256"] != sha(assignment_lock):
        raise ValueError("Unmasking key is for a different assignment")
    key_by_code = {r["unit"]: r for r in key["rows"]}
    review = read(lane / "review.json")["packets"]
    if len(review) != 6 or set(allowed) != set(key_by_code) or set(allowed) != {r["unit"] for r in review}:
        raise ValueError("A registered review packet was lost or replaced")
    by_task = {}
    for score in review:
        unit = score["unit"]
        seen = key_by_code[unit]
        if score["source_sha256"] != allowed[unit]["sha256"]:
            raise ValueError(f"Wrong supplied packet referenced: {unit}")
        dimensions = {name: value["b"] for name, value in score["per_dimension"].items()}
        if set(dimensions) != {"C", "E", "R"} or any(x not in (0, 1) for x in dimensions.values()):
            raise ValueError(f"Invalid per-dimension evidence verdict: {unit}")
        if sum(dimensions.values()) != score["K"] or not 0 <= score["K_strict"] <= score["K"]:
            raise ValueError(f"Invalid total evidence verdict: {unit}")
        by_task.setdefault(seen["task"], {})[seen["arm"]] = {
            "unit": unit, "pair": seen["ranked_pair"], "dimension": dimensions,
            "K": score["K"], "K_strict": score["K_strict"], "complete": score["complete"],
        }
    changes = []
    for task, arms in sorted(by_task.items()):
        old, new = arms["coverage"], arms["selected"]
        difference = new["K"] - old["K"] if old["complete"] and new["complete"] else None
        changes.append({"task": task, **arms, "difference": difference})
    counts = Counter("missing" if r["difference"] is None else "win" if r["difference"] > 0
                     else "loss" if r["difference"] < 0 else "tie" for r in changes)
    result = {"scope": "All differently selected v50 pairs; independent anonymous history-only review.",
              "changed_pairs": changes, "tallies": dict(counts), "unchanged_history_pairs": 15,
              "assessed_on_the_same_rubric_generation_inputs": False,
              "baseline_and_selected_dimension_counts": {
                  arm: {d: sum(r[arm]["dimension"][d] for r in changes if r["difference"] is not None) for d in ("C", "E", "R")}
                  for arm in ("coverage", "selected")
              }}
    save(HERE / "blind_results.json", result)
    outgoing = (replay_lock, review_lock, assignment_lock, HERE / "blind_compare.py", HERE / "blind_results.json")
    save(HERE / "blind_results.lock.json", {"files": {str(path.relative_to(EXP)): sha(path) for path in outgoing}})
    print(dict(counts), [(r["task"], r["difference"]) for r in changes], flush=True)


if __name__ == "__main__":
    main()
