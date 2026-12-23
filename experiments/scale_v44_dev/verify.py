"""Offline validation of run custody, same-budget views and forecast comparison."""

from collections import Counter, defaultdict

import trial
from archive_view import compact
from register import HERE, read, require


def request(phase, identity):
    path = HERE / f"{phase}_inputs" / (identity + ".json")
    preflight = read(HERE / "preflight" / phase / (identity + ".json"))
    require(preflight["limit_bytes"] == 160000 and preflight["packet_sha256"] == identity, "Wrong frozen request identity or cap")
    if preflight["status"] != "eligible":
        require(not path.exists(), "Oversize request was materialized")
        return None, None
    payload = read(path)
    packed = trial.lib.packed({k: v for k, v in payload.items() if k != "instruction"})
    rendered = payload["instruction"] + "\n<protocol_data>\n" + packed + "\n</protocol_data>"
    size = len(rendered.encode())
    require(trial.lib.key(payload) == identity and preflight["prompt_utf8_bytes"] == size <= 160000, "Actual request bytes differ")
    return payload, size


def verify():
    trial.activate()
    for stage in ("design", "analysis_plan", "generation", "evaluation_inputs", "predictions", "analysis"):
        trial.lib.verify(stage)
    registry = {r["task"]: r for r in trial.registration()["tasks"]}
    lane = trial.read_lane("support")
    material = {(r["task"], r["slot"]): r for r in lane[1]["rows"]}
    joined = defaultdict(dict)
    sizes = defaultdict(list)
    for row in read(HERE / "gen_index.json"):
        task, arm = row["task"], row["arm"]
        view, cost = request("gen", row["gen_id"])
        if view is None:
            continue
        require("queries" not in view, "Generation packet contains Query data")
        sizes["gen"].append(cost)
        joined[task][arm] = view
        for i, slot in enumerate(row["pair"], 1):
            registered = registry[task]
            source = trial.packet(lane, material[task, slot], registered, slot, registered["support"][slot])
            expected = {**source["view"], "id": f"historical_{i}"}
            require(view["support"][i - 1] == expected, "Generation lost selected Support data")
    for cases in joined.values():
        if {"same_pair", "candidate"} <= cases.keys():
            baseline, candidate = cases["same_pair"], cases["candidate"]
            require(all(baseline[k] == candidate[k] for k in ("input", "support")), "Same-pair model inputs differ")
            references = {v["id"]: {e[0] for e in v["events"]} for v in candidate["support"]}
            for event in candidate["historical_evidence_index"]:
                require(set(event["native_event_addresses"]) <= references[event["history"]], "Index cites an absent historical event")
    score_view = defaultdict(set)
    for row in read(HERE / "score_index.json"):
        if row["score_id"]:
            actual, size = request("score", row["score_id"])
            if actual is not None:
                require("support" not in actual and "historical_evidence_index" not in actual, "Scorer packet leaked Support context")
                common = {k: v for k, v in actual.items() if k != "rubric"}
                require(trial.lib.key(common) == row["common_query_sha256"], "Scorers observed different conditions")
                score_view[row["task"]].add(compact(common))
                sizes["score"].append(size)
    require(all(len(v) == 1 for v in score_view.values()), "Non-common scoring packet in one task")
    scores = read(HERE / "development_results.json")["rows"]
    require(len(scores) == len({(r["task"], r["arm"], r["endpoint"]) for r in scores}) == 64, "Some forecast positions are missing")
    frozen_predictions = {(r["task"], r["arm"], r["endpoint"]): r for r in read(HERE / "predictions.json")}
    for result in scores:
        original = frozen_predictions[result["task"], result["arm"], result["endpoint"]]
        require(all(result[k] == original[k] for k in ("reason", "state", "evidence", "missing")), "A source reference overrode a prediction field")
        require(bool(result["reference_reason"]), "Reference reason is missing")
    primary = [r for r in scores if r["endpoint"] == "C" and r["strength"] == "direct"]
    for method in trial.ARMS:
        observed = Counter(r["reference"] for r in primary if r["arm"] == method)
        require(observed == Counter(violated=4, satisfied=1), "The direct C denominator changed")
    print("Verified 64 fixed positions, direct C 4 violations / 1 satisfied per arm, exact role and matched context.")
    print("Actual prompt bytes", {stage: [min(v), max(v)] for stage, v in sizes.items()})


if __name__ == "__main__":
    verify()
