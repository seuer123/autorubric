"""Compile the v37-registered four-arm generation intervention using only Support."""

import ast
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
OLD = EXP / "scale_v37_dev/selection_capacity"
DATA = EXP / "scale_v6_dev/prospective"
BASE = EXP / "scale_v6_dev/validation"
V9 = EXP / "scale_v9_dev/policy_selector"
ARMS = ("same_plain", "swap_plain", "same_indexed", "swap_indexed")
INDEX_NOTE = ("The optional index links a policy clause to two observations in the supplied "
              "examples. Check the cited observations in context. Apply the policy to the "
              "future execution independently.")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_bytes())


def verified(path, digest, files):
    check(sha256(path.read_bytes()).hexdigest() == digest, f"Binding changed for {path}")
    files.add(path)
    return path


def definitions(path, names, namespace):
    # Importing the entire historical runner also initializes unrelated study modules.
    # Compile the exact named function bodies into a private namespace instead.
    source = ast.parse(path.read_text(), filename=str(path))
    chosen = [n for n in source.body if isinstance(n, ast.FunctionDef) and n.name in names]
    check({n.name for n in chosen} == set(names), "Archived helper missing")
    exec(compile(ast.Module(chosen, []), str(path), "exec"), namespace)
    return namespace


def build_generation():
    """Return 16 logical slots and the absolute paths of all bound compiler inputs."""
    files = {Path(__file__).resolve()}
    reg = load(verified(OLD / "specificity_registration.lock.json",
                        "13e0314aef67c8a51b1ecde865f8e04fb7ac834536ac96c8d3f7c6bf9b9e9bf2", files))
    binding = reg["files"]
    def bound(path, entries):
        return verified(path, entries[str(path.relative_to(EXP))], files)
    previous = load(bound(OLD / "delivery.lock.json", binding))["files"]
    capacity = load(bound(OLD / "audit.json", previous))
    plan_inputs = load(bound(OLD / "plan.lock.json", previous))["bindings"]
    support_rows = load(bound(DATA / "source_roles.json", plan_inputs))["rows"]
    rolemap = {(r["task_alias"], f"S{r['ordinal']:02}"): r for r in support_rows
               if r["role"] == "support"}
    caprows = {r["task"]: r for r in capacity["rows"] if r["cohort"] == "development_v6"}
    # Only the generation design manifest and the four actual coverage INPUTS are read.
    design = load(verified(BASE / "design.lock.json",
                           "646e909269e3167c708cb5efc60fb43c03763dca7979f7dc40feaf9727287899", files))["files"]
    def archival(path):
        return verified(path, design[str(path.relative_to(EXP.parent))], files)
    gen_index = load(archival(BASE / "gen_index.json"))
    projection = verified(EXP / "scale_v3_dev/fresh/method.py",
                          "3ab07a394d5234810dd383f2cfb389e824033414f24d0772ae9af1232aa3dcc7", files)
    packing = verified(EXP / "scale_v1/study_io.py",
                       "3de7e9037894d11e6165c5f8de3f5c20bb56add68595d1e0cbd320c293d9342c", files)
    api = definitions(packing, ["packed"], {"json": json})
    evidence = definitions(projection, ["evidence", "requirement"], api)["evidence"]
    selector_path = bound(V9 / "selector.py", plan_inputs)
    bound(V9 / "clauses.json", plan_inputs)
    selector = {"__file__": str(selector_path)}
    exec(compile(selector_path.read_bytes(), str(selector_path), "exec"), selector)
    validator = definitions(bound(V9 / "audit.py", plan_inputs),
                            ["value", "validate_anchor", "validate_witness"], {})["validate_witness"]
    v37_replay = definitions(bound(OLD / "replay.py", previous),
                             ["anchor_replay", "verify_status"], {})["anchor_replay"]
    prepared = {}
    for r in reg["tasks"]:
        task, pair = r["task"], r["evidence_support"]
        source = load(bound(DATA / "generation" / (task + ".json"), binding))
        cap = caprows[task]
        traces = {s["trajectory_id"]: s for s in source["support_pool"]}
        check(source["task_id"] == task and cap["cross_model_strict_improvement"]
              and cap["cross_model_best"]["pair"] == pair, "Not a registered winning pair")
        roles = [rolemap[task, sid] for sid in pair]
        check(len({r["model"] for r in roles}) == len({r["source_record_sha256"] for r in roles}) == 2,
              "Two distinct Support models and executions required")
        for sid, role in zip(pair, roles):
            raw = json.dumps(traces[sid], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            check(cap["models"][sid] == role["model"]
                  and sha256(raw).hexdigest() == role["projected_trace_sha256"], "Support identity mismatch")
        key = gen_index[task]["coverage"]
        template = load(archival(BASE / "gen_inputs" / (key + ".json")))
        spec = {k: source[k] for k in ("objective", "policy", "endpoints")}
        def project(ids):
            return [evidence(traces[sid], f"example_{i}") for i, sid in enumerate(ids, 1)]
        check(set(template) == {"input", "support", "instruction"} and spec == template["input"]
              and template["support"] == [p for p, _ in project(r["coverage_support"])]
              and sha256(api["packed"](template).encode()).hexdigest() == key,
              "Archived strong coverage packet did not replay")
        projected = project(pair)
        selected = dict(policy=source["policy"], endpoints=source["endpoints"],
                        support_pool=[traces[sid] for sid in pair])
        replay = selector["select_pair"](selected, pair)
        witnesses = replay["witnesses"]
        for w in witnesses:
            validator(selected, w)
        checks = sum(v37_replay(selected, w) for w in witnesses)
        check(replay["selected"] == pair and replay["rank"] == cap["cross_model_best"]["rank"]
              and checks == cap["cross_model_best"]["native_anchors"] and witnesses,
              "The registered v9 pair evidence did not replay")
        # Fixed size: the first witness in the frozen selector's canonical order.
        # For these four pairs that is the cabin observation in both native lookup receipts.
        witness = witnesses[0]
        clause = witness["left"]["clause"]
        addresses, native = [], []
        for side, sid, (model_trace, lookup) in zip(("left", "right"), pair, projected):
            atom = witness[side]
            check(atom["support"] == sid and atom["clause"] == clause
                  and atom["axis"] == "business_cabin_exception", "Unexpected registered first witness")
            fact, = [f for f in atom["facts"] if f["path"] == ["result", "cabin"]]
            alias, = [a for a, original in lookup.items() if original == fact["event"]]
            ev, = [e for e in model_trace["events"] if e[0] == alias]
            native_payload = json.loads(ev[2])
            check(ev[1] == "tool" and native_payload["result"]["cabin"] == fact["value"]
                  and native_payload["result"][atom["object_field"]] == atom["object"],
                  "Projected address does not identify the validated native receipt")
            addresses.append({"example": model_trace["id"], "event": alias})
            native.append({"trajectory_id": sid, **addresses[-1],
                           "native_event": fact["event"], "field": fact["path"]})
        prepared[task] = dict(template=template, pair=pair, support=[p for p, _ in projected],
                              index={"policy_id": clause["id"], "observations": addresses},
                              native=native, count=len(witnesses))
    donors = {}
    for swap in reg["donors"]:
        a, b = swap["tasks"]
        check(a != b and a not in donors and b not in donors and swap["symmetric_pair_swap"], "Invalid donor")
        donors.update({a: b, b: a})
    check(len(donors) == len(prepared) == 4 and set(donors) == set(prepared), "Incomplete donor grid")
    slots = []
    for task, target in prepared.items():
        for arm in ARMS:
            donor = task if arm.startswith("same_") else donors[task]
            origin = prepared[donor]
            template = target["template"]
            check(all(template["input"][k] == origin["template"]["input"][k] for k in ("endpoints","policy"))
                  and template["instruction"] == origin["template"]["instruction"], "Unequal donor contexts")
            packet = deepcopy({**template, "support": origin["support"]})
            indexed = arm.endswith("_indexed")
            if indexed:
                packet["instruction"] += " " + INDEX_NOTE
                packet["observation_index"] = deepcopy(origin["index"])
            slots.append(dict(task=task, arm=arm, donor_task=donor, trajectory_ids=list(origin["pair"]),
                              packet=packet, available_witness_count=origin["count"],
                              indexed_native_addresses=deepcopy(origin["native"]) if indexed else []))
    return slots, sorted(files)
