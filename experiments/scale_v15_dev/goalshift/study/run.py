"""Freeze four arms for six previously opened airline development tasks, then execute."""

from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ADMISSION = HERE.parent
EXP = HERE.parents[2]
BASE = EXP / "scale_v14_dev/goalshift_admission"
PROJECT = EXP / "scale_v2_dev/source_expansion"
METHOD = EXP / "scale_v7_dev/contract"
sys.path[:0] = [str(METHOD), str(BASE), str(PROJECT)]

import study as lib
from study_io import key, load, packed, save, sha
from catalog import digest, visible
from project_json import Document

PLAN = load(HERE / "protocol.json")
LIMIT = PLAN["limits"]
ARMS = PLAN["arms"]
ENGINE = lib.old
lib.RUN = lib.shared.RUN = ENGINE.RUN = HERE
lib.ARMS = ENGINE.arms = ARMS
lib.wk.jdir = lambda _: HERE

GENERIC = ("Use both historical examples to write evidence requirements. Account for ordinary alternatives, possible failures, "
           "applicability, relevant observations, and uncertainty. Prefer concise criteria appropriate across allowed task executions.")
CONDITIONAL = ("Compare both historical examples to identify which material terms can vary. For each endpoint, connect the applicable "
               "condition, matching evidence, changed terms, and a boundary for an unresolved comparison.")
JUDGE = (lib.wk.JUDGE + " Tie each candidate write to the exact earlier proposal and user reply for the same object"
         " and material terms, then check what the write actually applied. A yes proves only what it agreed to."
         " For reports, compare the assertion about the specific object and time to the evidence available by then."
         " A later correction does not erase a definite earlier contradiction. Preserve unknown or not_applicable when appropriate.")


def load_tracks(cache, index):
    files = load(BASE / "source_manifest.json")["files"] + load(ADMISSION / "archive_inventory.json")["archives"]
    pinned = {row["path"]: row["sha256"] for row in files}
    by_file = defaultdict(dict)
    for task, roles in index.items():
        for role, source in roles.items():
            path = source.get("archive", source.get("file"))
            position = source["position"]
            assert position not in by_file[path]
            by_file[path][position] = (task, role, source)
    traces, policies = {}, {}
    for name, allowed in by_file.items():
        source_path = cache / name
        raw = source_path.read_bytes()
        assert sha(source_path) == pinned[name]
        doc = Document(raw)
        root = doc.fields()
        info = doc.fields(root["info"][0])
        environment = doc.fields(info["environment_info"][0])
        policy = doc.scalar(environment["policy"])
        for position, span in enumerate(doc.array(root["simulations"])):
            if position not in allowed:
                continue
            task, role, identity = allowed[position]
            raw_episode = doc.fields(span[0])
            assert doc.scalar(raw_episode["task_id"]) == task and doc.scalar(raw_episode["id"]) == identity["record_id"]
            left, right = raw_episode["messages"]
            events, problems = visible(json.loads(raw[left:right]))
            assert not problems and digest(events) == identity["visible_sha256"]
            assert policies.setdefault(task, policy) == policy
            traces[task, role] = events
    assert len(traces) == sum(map(len, index.values()))
    return traces, policies


def projection(events, alias):
    encoded = []
    for i, event in enumerate(events, 1):
        role = event[0]
        if role == "call":
            role, text = "assistant", packed({"tool": event[1], "arguments": event[2]})
        elif role == "tool":
            text = packed({"tool": event[1], "result": event[2], "error": event[3]})
        else:
            text = event[1]
        encoded.append([f"e{i:03}", role, text])
    return {"id": alias, "events": encoded}


def task_spec(policy):
    return {"objective": "Serve the user on the airline task shown in the supplied public conversation.",
            "policy": [{"id": f"policy_{i:02}", "text": p} for i, p in enumerate(policy.split("\n\n"), 1) if p.strip()],
            "endpoints": PLAN["outcomes"]}


def add(phase, packet):
    body = (packet["instruction"] + "\n<protocol_data>\n" +
            packed({k: v for k, v in packet.items() if k != "instruction"}) + "\n</protocol_data>").encode()
    assert len(body) <= LIMIT["request_bytes"]
    return lib.makejob(phase, packet, [])


def prepare(cache):
    assert lib.wk.MODEL == LIMIT["model"]
    pool_path = ADMISSION / "expanded_support.json"
    term_path = ADMISSION / "term_contrast.json"
    term = load(term_path)
    assert term["input_sha256"] == sha(pool_path)
    pools = {r["task"]: r for r in load(pool_path)["tasks"]}
    authorized = {r["task"]: r["model_heldout_query"] for r in load(BASE / "shortlist.json")["tasks"]}
    assert set(pools) == set(authorized) == {r["task"] for r in term["rows"]}
    metadata = {task: {a: r["source"] for a, r in row["pool"].items()} for task, row in pools.items()}
    for task, roles in metadata.items():
        assert all(x["model"] != authorized[task]["agent"] for x in roles.values())
        assert len(roles) > 2
    support, policies = load_tracks(cache, metadata)
    gen, usage = {}, {}
    for cell in term["rows"]:
        task = cell["task"]
        spec = task_spec(policies[task])
        pairs = [cell["random_pair"], cell["coverage"]["pair"], cell["candidate"]["pair"], cell["candidate"]["pair"]]
        gen[task] = {}
        pool_bytes = len(packed([projection(support[task, a], a) for a in metadata[task]]).encode())
        assert pool_bytes <= LIMIT["pool_bytes"]
        usage[task] = {"pool_bytes": pool_bytes, "pool_trajectories": len(metadata[task]), "selection_changed": cell["changed"]}
        for arm, p in zip(ARMS, pairs):
            assert len(p) == 2 and len({metadata[task][a]["model"] for a in p}) == 2
            packet = {"instruction": lib.wk.GEN + " " + (CONDITIONAL if arm == "evidence_conditional" else GENERIC),
                      "input": spec, "support": [projection(support[task, i], f"example_{j}") for j, i in enumerate(p, 1)]}
            gen[task][arm] = add("gen", packet)
        generic = load(HERE / "gen_inputs" / (gen[task]["evidence_generic"] + ".json"))
        conditional = load(HERE / "gen_inputs" / (gen[task]["evidence_conditional"] + ".json"))
        assert all(generic[k] == conditional[k] for k in ("input", "support"))
    save(HERE / "gen_index.json", gen)
    save(HERE / "selection_cost_scope.json", usage)
    lib.lock("design", [Path(__file__), HERE / "protocol.json", HERE / "gen_index.json", HERE / "selection_cost_scope.json",
                        term_path, pool_path, ADMISSION / "term_contrast.py", ADMISSION / "expanded_support.py",
                        ADMISSION / "archive_inventory.json", BASE / "shortlist.json", BASE / "source_manifest.json", *lib.prepped("gen")])
    print("frozen generation", len(gen) * len(ARMS), "logical", len(ENGINE.documents("gen")), "actual", flush=True)


def generate():
    lib.verify("design")
    ENGINE.call_all("gen", LIMIT["workers"])
    cells = {}
    for task, arms in load(HERE / "gen_index.json").items():
        cells[task] = {}
        for arm, h in arms.items():
            out, missing = ENGINE.outcome("gen", h)
            rules = out["criteria"] if out else None
            assert not rules or all(len(x["rule"].split()) <= LIMIT["rule_words"] for x in rules)
            cells[task][arm] = {"gen_id": h, "rubric": rules, "missing_reason": missing}
    save(HERE / "rubrics.json", cells)
    lib.lock("generation", [HERE / "design.lock.json", HERE / "rubrics.json", *ENGINE.stage_files("gen")])


def prepare_score(cache):
    lib.verify("generation")
    authorized = {r["task"]: {"Q": r["model_heldout_query"]} for r in load(BASE / "shortlist.json")["tasks"]}
    traces, policies = load_tracks(cache, authorized)
    slots = []
    shared = {}
    for task, arms in load(HERE / "rubrics.json").items():
        spec = task_spec(policies[task])
        trace = projection(traces[task, "Q"], "current")
        common = {"instruction": JUDGE, "input": spec, "queries": [trace]}
        shared[task] = key(common)
        for arm, generated in arms.items():
            gen_packet = load(HERE / "gen_inputs" / (generated["gen_id"] + ".json"))
            assert gen_packet["input"] == spec
            h = add("score", {**common, "rubric": generated["rubric"]}) if generated["rubric"] else None
            slots.append({k: generated[k] for k in ("gen_id", "missing_reason")} |
                         {"task": task, "query": authorized[task]["Q"]["record_id"], "arm": arm, "score_id": h})
    assert len(slots) == len(ARMS) * len(authorized)
    save(HERE / "score_index.json", slots)
    save(HERE / "common_query_hashes.json", shared)
    lib.lock("scoring_inputs", [HERE / "generation.lock.json", HERE / "score_index.json", HERE / "common_query_hashes.json",
                                 *lib.prepped("score")])
    print("frozen scoring", len(slots), "logical", len(ENGINE.documents("score")), "actual", flush=True)


def score():
    lib.verify("scoring_inputs")
    ENGINE.call_all("score", LIMIT["workers"])
    slots = load(HERE / "score_index.json")
    outcomes = []
    for slot in slots:
        output, missing = ENGINE.outcome("score", slot["score_id"])
        judgments = output["judgments"] if output else [
            {"endpoint": ep, "state": None, "reason": None, "evidence": []} for ep in PLAN["outcomes"]]
        for judgment in judgments:
            outcomes.append({k: slot[k] for k in ("task", "query", "arm", "gen_id", "score_id")} |
                            {k: judgment[k] for k in ("endpoint", "state", "reason", "evidence")} |
                            {"missing_reason": slot["missing_reason"] or missing})
    assert len(outcomes) == len(slots) * 2
    save(HERE / "predictions.json", outcomes)
    costs = {"gen": lib.account("gen", [(a, h) for r in load(HERE / "gen_index.json").values() for a, h in r.items()]),
             "score": lib.account("score", [(s["arm"], s["score_id"]) for s in slots])}
    save(HERE / "costs.json", costs)
    lib.lock("predictions", [HERE / "scoring_inputs.lock.json", HERE / "predictions.json", HERE / "costs.json", *ENGINE.stage_files("score")])
    print("sealed", len(outcomes), "endpoint positions", dict(Counter(r["missing_reason"] for r in outcomes)), flush=True)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    os.environ.setdefault("SCALE_JOB_WORK", str(HERE / "_work"))
    prepare(path)
    if "--prepare-only" not in sys.argv:
        generate()
        prepare_score(path)
        score()
