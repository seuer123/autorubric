"""Verify paired contexts, runtime isolation and all registered result positions offline."""

from collections import defaultdict

import bootstrap
from cohort import HERE, need, read


def load_input(lib, phase, identity):
    path = HERE / f"{phase}_inputs" / f"{identity}.json"
    receipt = read(HERE / "preflight" / phase / f"{identity}.json")
    need(receipt["limit_bytes"] == 160000 and receipt["packet_sha256"] == identity, "Request cap or identity changed")
    if receipt["status"] != "eligible":
        need(not path.exists(), "An over-cap input was offered to the model")
        return None, None
    payload = read(path)
    data = lib.packed({k: v for k, v in payload.items() if k != "instruction"})
    size = len((payload["instruction"] + "\n<protocol_data>\n" + data + "\n</protocol_data>").encode())
    need(size == receipt["prompt_utf8_bytes"] <= 160000 and lib.key(payload) == identity, "Production request did not match budget receipt")
    views = payload.get("support", payload.get("queries", []))
    need(all(not bootstrap.flags({"view": view}) for view in views), "A restricted input reached the model packet")
    return payload, size


def verify():
    bootstrap.configure()
    import experiment
    experiment.activate()
    lib = experiment.lib
    for stage in ("design", "generation", "evaluation_inputs", "predictions", "analysis"):
        lib.verify(stage)
    generation = read(HERE / "gen_index.json")
    scores = read(HERE / "score_index.json")
    predictions = read(HERE / "predictions.json")
    joined = read(HERE / "office_transfer_results.json")
    need(len(generation) == 40 and len(scores) == 80 and len(predictions) == len(joined["rows"]) == 160, "Registered grid changed")
    omitted = {(e["task"], e["slot"]) for e in read(HERE / "runtime_guard.json")["isolated_roles"]}
    pairs, variants, sizes = defaultdict(dict), defaultdict(set), defaultdict(list)
    for row in generation:
        need(not any((row["task"], s) in omitted for s in row["pair"]), "Generation selected an isolated source")
        if row["gen_id"]:
            packet, bytes_used = load_input(lib, "gen", row["gen_id"])
            if packet:
                need("queries" not in packet, "Generation packet is not Support-only")
                sizes["gen"].append(bytes_used)
                pairs[row["task"]][row["arm"]] = packet
    for task, arms in pairs.items():
        if {"same_pair", "candidate"} <= arms.keys():
            need(all(arms["same_pair"][k] == arms["candidate"][k] for k in ("input", "support")), f"Same-pair treatment drifted {task}")
    for row in scores:
        if row["score_id"]:
            need((row["task"], row["query"]) not in omitted, "Scoring used an isolated input")
            packet, bytes_used = load_input(lib, "score", row["score_id"])
            if packet:
                need("support" not in packet and len(packet["queries"]) == 1, "Evaluator received disallowed material")
                common = {k: v for k, v in packet.items() if k != "rubric"}
                need(lib.key(common) == row["common_query_sha256"], "Scorer context differs by arm")
                variants[row["task"], row["query"]].add(row["common_query_sha256"])
                sizes["score"].append(bytes_used)
    need(all(len(v) == 1 for v in variants.values()), "An arm read a different Query")
    numbers = {(r["task"], r["query"], r["endpoint"], r["arm"]): r for r in predictions}
    for row in joined["rows"]:
        actual = numbers[(row["task"], row["query"], row["endpoint"], row["arm"])]
        need(all(actual[k] == row[k] for k in ("state", "reason", "evidence", "missing")), "Reference join modified a model field")
    print("Verified 40 generation positions, 80 scoring positions, 160 endpoints, same-pair inputs, role isolation and matched Queries.")
    print("Request byte ranges", {name: [min(v), max(v)] for name, v in sizes.items()})


if __name__ == "__main__":
    verify()
