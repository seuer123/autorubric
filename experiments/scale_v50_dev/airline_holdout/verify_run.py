"""Read-only independent audit of v50 prepared packets and sealed responses. No runner/source execution."""
import argparse
import ast
import hashlib
import itertools
import json
import re
from collections import Counter
from pathlib import Path

HOME = Path(__file__).resolve().parent
EXP = HOME.parents[1]
REPO = EXP.parent
REGISTER = "163a02344882a704beb270bbc52cf7f7bd4d214803e8de2623b77ac7e8f6cfdf"
PRIOR = "444ae9ab3d85b6bb01d9995c5380bf7bd65ddfaa00eecf9ee5f6cfeff3fe40ba"
ARM = ("random", "coverage", "same_pair", "candidate")
ENDS = ("C", "R")
USE = "gpt-6.2-astra"


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def sha(p):
    return digest(p.read_bytes())


def data(p):
    return json.loads(p.read_bytes())


def load(n):
    return data(HOME / n)


def pack(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def check_lock(path, parent):
    obj = data(path)
    for n, value in obj["files"].items():
        p = (parent / n).resolve()
        require(p.is_relative_to(REPO) and sha(p) == value, "Digest mismatch " + str(p))
    return obj


def unique(rows, cols):
    keys = {tuple(r[k] for k in cols): r for r in rows}
    require(len(keys) == len(rows), "Repeated positions")
    return keys


def prepared(phase, req_id, expected):
    require(
        digest(pack(expected).encode()) == req_id, "Rebuilt packet identity " + phase
    )
    pf = load(f"preflight/{phase}/{req_id}.json")
    prompt = (
        expected["instruction"]
        + "\n<protocol_data>\n"
        + pack({k: v for k, v in expected.items() if k != "instruction"})
        + "\n</protocol_data>"
    )
    n = len(prompt.encode())
    stat = "eligible" if n <= 160000 else "oversize"
    require(
        pf
        == dict(
            phase=phase,
            packet_sha256=req_id,
            prompt_utf8_bytes=n,
            limit_bytes=160000,
            status=stat,
        ),
        "Prompt budget receipt",
    )
    p = HOME / f"{phase}_inputs/{req_id}.json"
    require(p.exists() == (stat == "eligible"), "Eligibility/input relation")
    if p.exists():
        require(pack(data(p)) == pack(expected), "Different authored/archived packet")


def prompts():
    path = EXP / "scale_v1/run_study.py"
    tree = ast.parse(path.read_text())
    vals = {}
    for st in tree.body:
        if (
            not isinstance(st, ast.Assign)
            or len(st.targets) != 1
            or not isinstance(st.targets[0], ast.Name)
        ):
            continue
        name = st.targets[0].id
        if name in ("POLICY", "MODEL"):
            vals[name] = ast.literal_eval(st.value)
        elif name in ("GEN", "JUDGE"):
            require(
                isinstance(st.value, ast.BinOp) and isinstance(st.value.op, ast.Add),
                "Worker preamble has changed",
            )
            vals[name] = vals[st.value.left.id] + ast.literal_eval(st.value.right)
    require(
        vals["MODEL"] == USE and 'model_reasoning_effort="medium"' in path.read_text(),
        "Worker method settings",
    )
    return vals


def source_inputs():
    roots = HOME / "registration.lock.json"
    require(sha(roots) == REGISTER, "Wrong v50 registration")
    check_lock(roots, HOME)
    old = EXP / "scale_v49_dev/airline_reserve"
    require(
        sha(old / "registration.lock.json") == PRIOR, "Wrong ancestral v49 registration"
    )
    o = check_lock(old / "registration.lock.json", old)
    prior = data(old / "registration.json")
    reg = load("registration.json")
    protocol = load("protocol.json")
    ordered = reg["ordered_tasks"]
    require(
        ordered == prior["protected_other_18"] and len(set(ordered)) == 18,
        "Wrong remaining population",
    )
    ancestral = {r["task"]: r for r in prior["tasks"]}
    for row in reg["tasks"]:
        require(ancestral[row["task"]] == row, "Changed ancestral role/scene/policy")
    require(
        reg["method_protocol_sha256"] == sha(HOME / "protocol.json")
        and list(ARM) == protocol["arms"],
        "Protocol/arms changed",
    )
    budget = protocol["budgets"]
    require(
        [
            budget[k]
            for k in (
                "model",
                "effort",
                "candidate_pool",
                "selected",
                "independent_queries",
                "max_attempts_per_unique_packet",
                "max_bytes_per_request",
                "max_words_per_endpoint",
            )
        ]
        == [USE, "medium", 3, 2, 1, 2, 160000, 120],
        "Budget changed",
    )
    s = HOME / "support_material"
    sup = check_lock(s / "delivery.lock.json", s)
    require(sup["registration_sha256"] == REGISTER, "Support binding")
    for path, val in sup["code_sha256"].items():
        require(sha(EXP / path) == val, "Support implementation drift")
    costs = data(s / "costs.json")
    sel = data(s / "selection.json")
    mat = data(s / "materials.json")
    require(
        set(mat) == set(sel["tasks"]) == set(sel["source"]) == set(ordered),
        "Support task coverage",
    )
    require(
        costs["registered_supports"] == 54
        and (costs["model_calls"], costs["query_bodies_read"], costs["outcomes_read"])
        == (0, 0, 0),
        "Support access receipts",
    )
    qroot = HOME / "query_material"
    qseal = check_lock(qroot / "material.lock.json", qroot)
    qm = data(qroot / "manifest.json")
    qindex = {r["task"]: r for r in qm["rows"]}
    require(
        qseal["registration_sha256"] == qm["registration_sha256"] == REGISTER
        and qseal["ready"] == 18
        and set(qindex) == set(ordered),
        "Query source closure",
    )
    qv = {}
    role_ids = set()
    raw_hashes = set()
    seen_roles = set()
    for r in reg["tasks"]:
        t = r["task"]
        q = r["roles"]["Q1"]
        roles = r["roles"]
        opt = sel["tasks"][t]
        require(
            set(roles) == {"Q1", "S1", "S2", "S3"}
            and len({v["agent"] for v in roles.values()})
            == len({v["user_model"] for v in roles.values()})
            == 4,
            "Agent or user split",
        )
        require(
            {v["policy_sha256"] for v in roles.values()} == {r["policy_sha256"]}
            and {v["scene_sha256"] for v in roles.values()}
            == {r["initial"]["embedded_scene_with_persona_sha256"]},
            "Policy/scene mismatch",
        )
        for v in roles.values():
            role_ids.add(v["record_id"])
            raw_hashes.add(v["visible_sha256"])
            seen_roles.add((v["file"], v["position"]))
        for slot in ("S1", "S2", "S3"):
            sd = sel["source"][t][slot]
            v = roles[slot]
            require(
                all(
                    v[k] == sd[k]
                    for k in (
                        "record_id",
                        "archive_sha256",
                        "position",
                        "visible_sha256",
                        "policy_sha256",
                        "scene_sha256",
                        "events",
                    )
                ),
                "Wrong Support slot",
            )
            ev = mat[t]["support"][slot]["events"]
            require(
                [e[0] for e in ev] == [f"e{i:03}" for i in range(1, v["events"] + 1)],
                "Support event identity",
            )
        options = list(itertools.combinations(("S1", "S2", "S3"), 2))

        def ranked(pair):
            b = json.dumps(
                [reg["prior_seed"], t, list(pair)],
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
            return digest(b)

        require(
            opt["pairs_evaluated"] == 3
            and all(
                tuple(opt[arm]) in options for arm in ("random", "coverage", "evidence")
            ),
            "Selected two",
        )
        require(list(min(options, key=ranked)) == opt["random"], "Random baseline")
        require(
            opt["changed"]
            == opt["evidence_strict_gain"]
            == (opt["evidence"] != opt["coverage"])
            and len(opt["witnesses"]) <= 2,
            "Strict evidence mechanism",
        )
        for w in opt["witnesses"]:
            for slot, side in zip(opt["evidence"], ("left", "right")):
                require(
                    set(w[side]) <= {v[0] for v in mat[t]["support"][slot]["events"]},
                    "Invalid witness pointer",
                )
        qr = qindex[t]
        require(
            qr["status"] == "ready"
            and qr["record_id"] == q["record_id"]
            and qr["source_git_blob"] == q["archive_git_blob"]
            and qr["visible_sha256"] == q["visible_sha256"]
            and qr["policy_sha256"] == q["policy_sha256"],
            "Query identity",
        )
        path = qroot / qr["packet"]
        require(
            sha(path) == qr["packet_sha256"]
            and path.stat().st_size == qr["compact_bytes"],
            "Query packet bytes",
        )
        obj = data(path)
        ev = obj["view"]["events"]
        qv[t] = obj["view"]
        require(
            obj["view"]["id"] == "current"
            and [e[0] for e in ev] == [f"e{i:03}" for i in range(1, q["events"] + 1)],
            "Query event identity",
        )
        require(
            {k: obj[k] for k in ("objective", "policy", "endpoints")} == mat[t]["input"]
            and obj["endpoints"] == protocol["endpoints"]
            and obj["objective"] == protocol["objective"],
            "Different S/Q context",
        )
    require(
        len(seen_roles) == len(role_ids) == len(raw_hashes) == 72,
        "Repeated registered roles",
    )
    return ordered, protocol, mat, sel["tasks"], qv, qm


def stage_lock(name):
    return check_lock(HOME / f"{name}.lock.json", REPO)


def compare_file_set(phase, ids):
    actual = {f.stem for f in (HOME / "preflight" / phase).glob("*.json")}
    require(actual == set(ids), "Orphan or lost planned packets")
    available = {
        i for i in actual if load(f"preflight/{phase}/{i}.json")["status"] == "eligible"
    }
    require(
        {f.stem for f in (HOME / f"{phase}_inputs").glob("*.json")} == available,
        "Physical input set differs",
    )
    require(
        {f.stem for f in (HOME / f"{phase}_outputs").glob("*.json")} <= available,
        "Physical output has no matching input",
    )
    require(
        {f.parent.name for f in (HOME / f"attempts/{phase}").glob("*/*.json")}
        <= available,
        "Attempt has no matching input",
    )


def raw_output(phase, i):
    if i is None:
        return None
    path = HOME / f"{phase}_outputs/{i}.json"
    if not path.exists():
        return None
    doc = data(path)
    raw = doc["raw"].strip()
    if raw.startswith("```") and raw.endswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    body = json.loads(raw)
    require(
        doc["packet_sha256"] == i
        and doc["model_requested"] == USE
        and not doc.get("tool_events")
        and body == doc["output"],
        "Raw response or model differs",
    )
    return body


def costs(phase, slots):
    out = {}
    for a in (*ARM, "physical_union"):
        ids = [i for arm, i in slots if i and (a == "physical_union" or a == arm)]
        if a == "physical_union":
            ids = sorted(set(ids))
        c = Counter()
        usage = Counter()
        b = 0
        for i in ids:
            pf = load(f"preflight/{phase}/{i}.json")
            receipts = sorted((HOME / f"attempts/{phase}/{i}").glob("*.json"))
            require(
                len(receipts) <= 2 and not (pf["status"] == "oversize" and receipts),
                "Attempt cap",
            )
            checks = [data(f) for f in receipts]
            require(
                [int(f.stem) for f in receipts] == list(range(1, len(receipts) + 1)),
                "Attempt sequence",
            )
            c["positions_or_unique_packets"] += 1
            c["oversize"] += int(pf["status"] == "oversize")
            for x in checks:
                # The worker includes the model in successful receipts. Failed receipts
                # retain raw output, usage and error, with the requested model bound by code.
                require(
                    x["status"] in ("ok", "failed")
                    and (
                        x.get("model") == USE
                        or ("model" not in x and x["status"] == "failed")
                    ),
                    "Unexpected attempt status/model",
                )
                c["attempts"] += 1
                c["failed_attempts"] += int(x["status"] != "ok")
                c["attempts_without_usage"] += int(not x.get("usage"))
                c["attempts_with_tool_events"] += int(bool(x.get("tool_events")))
                usage.update(x.get("usage") or {})
            successes = [j for j, x in enumerate(checks, 1) if x["status"] == "ok"]
            if (HOME / f"{phase}_outputs/{i}.json").is_file():
                require(
                    successes == [len(receipts)]
                    and load(f"{phase}_outputs/{i}.json")["attempt"] == successes[0],
                    "Successful attempt does not match stored response",
                )
            elif pf["status"] == "eligible":
                require(
                    len(receipts) == 2
                    or (HOME / f"exceptions/{phase}/{i}.json").exists(),
                    "Unexplained terminal missing request",
                )
            b += pf["prompt_utf8_bytes"] * len(receipts)
        out[a] = dict(
            counts=dict(c),
            observed_usage_sum=dict(usage),
            attempted_prompt_bytes=b,
            logical_slots_without_input=sum(
                i is None and (a == "physical_union" or a == arm) for arm, i in slots
            ),
        )
    return out


def audit(phase):
    tasks, p, materials, sel, queries, qm = source_inputs()
    pre = prompts()
    stage_lock("generation_design")
    gen = unique(load("gen_index.json"), ("task", "arm", "endpoint"))
    grid = set(itertools.product(tasks, ARM, ENDS))
    require(set(gen) == grid and len(gen) == 144, "Generation denominator")
    for (t, a, e), r in gen.items():
        choice = sel[t]
        pair = choice[a if a in ("random", "coverage") else "evidence"]
        require(pair == r["pair"], "Wrong Support pair")
        obj = materials[t]
        sp = obj["input"]
        support = [
            {**obj["support"][slot], "id": f"example_{j}"}
            for j, slot in enumerate(pair, 1)
        ]
        req = {
            "instruction": pre["GEN"] + " " + p["common_gen"],
            "input": {**sp, "endpoints": {e: sp["endpoints"][e]}},
            "support": support,
        }
        if a == "candidate":
            req["instruction"] += " " + p[f"candidate_{e}"]
            if choice["witnesses"]:
                req["historical_contrast_index"] = [
                    {
                        "operation": w["operation"],
                        "contrast": w["feature"],
                        "category": w["subcategory"],
                        "example_1_events": w["left"],
                        "example_2_events": w["right"],
                    }
                    for w in choice["witnesses"]
                ]
        prepared("gen", r["gen_id"], req)
    gids = [(r["arm"], r["gen_id"]) for r in gen.values()]
    compare_file_set("gen", [i for _, i in gids])
    report = {
        "registration": REGISTER,
        "tasks": 18,
        "unique_support_roles": 54,
        "heldout_queries": 18,
        "task_arm_contexts": 72,
        "logical_generation_slots": 144,
        "unique_generation_requests": len(set(i for _, i in gids)),
        "strict_selection_changes": sum(s["changed"] for s in sel.values()),
        "source_query_bytes_unique": qm["source_bytes_unique"],
        "projected_query_bytes": qm["projection_bytes"],
        "generation_results_sealed": (HOME / "generation_results.lock.json").exists(),
    }
    prior_limits = data(EXP / "scale_v49_dev/endpoint_budget/protocol.json")["budget"]
    budget = p["budgets"]
    overlap = {
        "hard_words": "max_words_per_endpoint",
        "prompt_bytes": "max_bytes_per_request",
        "attempts_per_request": "max_attempts_per_unique_packet",
        "model": "model",
    }
    require(
        all(prior_limits[k] == budget[v] for k, v in overlap.items()),
        "Earlier shared request limits differ",
    )
    report.update(
        v49_shared_limits_verified=list(overlap),
        registered_query_events=sum(len(q["events"]) for q in queries.values()),
        same_pair_generic_and_candidate=sum(
            gen[t, "same_pair", e]["pair"] == gen[t, "candidate", e]["pair"]
            for t in tasks
            for e in ENDS
        ),
        same_pair_and_coverage_generic_identical_requests=sum(
            gen[t, "same_pair", e]["gen_id"] == gen[t, "coverage", e]["gen_id"]
            for t in tasks
            for e in ENDS
        ),
        tasks_with_witness_index=sum(bool(s["witnesses"]) for s in sel.values()),
    )
    if phase == "gen" and not report["generation_results_sealed"]:
        return report
    stage_lock("generation_results")
    gens = unique(load("gen_status.json"), ("task", "arm", "endpoint"))
    require(set(gens) == grid, "Generation result denominator")
    for k, r in gens.items():
        require(all(r[n] == v for n, v in gen[k].items()), "Generation row mutated")
        out = raw_output("gen", r["gen_id"])
        if out:
            require(
                len(out["criteria"]) == 1
                and out["criteria"][0] == r["rule"]
                and set(r["rule"]) == {"endpoint", "rule"}
                and r["rule"]["endpoint"] == k[2]
                and 0 < len(r["rule"]["rule"].split()) <= 120
                and r["missing_reason"] is None,
                "Rubric result",
            )
        else:
            require(r["rule"] is None and r["missing_reason"], "Missing generation")
    pointer = re.compile(r"\b(?:example[ _-]?[12]|e\d{3,})(?:\b|_)", re.I)
    report["rubrics_with_literal_example_or_event_pointers"] = sum(
        bool(pointer.search(r["rule"]["rule"])) for r in gens.values() if r["rule"]
    )
    gcost = costs("gen", gids)
    report["generation_physical_counts"] = gcost["physical_union"]["counts"]
    report["unavailable_rule_positions"] = sum(r["rule"] is None for r in gens.values())
    if phase == "gen":
        return report
    stage_lock("score_design")
    for reader, ref, meta in [
        ("reader_a", "reference.lock.json", "material_bindings.json"),
        ("reader_b", "delivery.lock.json", "materials.json"),
    ]:
        rd = HOME / reader
        require(
            check_lock(rd / ref, rd)["registration_sha256"] == REGISTER,
            "Reader reference source",
        )
        metadata = data(rd / meta)["rows"]
        expected = {
            t
            for t, v in load("registration.json")["reader_assignment"].items()
            if v == reader
        }
        if not expected:
            expected = set(load("registration.json")["reader_assignment"][reader])
        require(
            len(metadata) == 9 and {r["task"] for r in metadata} == expected,
            "Reader allocation",
        )
        src = {r["task"]: r for r in qm["rows"]}
        for r in metadata:
            m = src[r["task"]]
            require(
                r["record_id"] == m["record_id"]
                and r["archive_git_blob"] == m["source_git_blob"]
                and r["visible_sha256"] == m["visible_sha256"]
                and r["policy_sha256"] == m["policy_sha256"],
                "Reference source differs from grading source",
            )
    scores = unique(load("score_index.json"), ("task", "arm"))
    require(set(scores) == set(itertools.product(tasks, ARM)), "Scoring denominator")
    for (t, a), r in scores.items():
        require(
            r["query"] == "Q1"
            and r["gen"]
            == {
                e: {k: gens[t, a, e][k] for k in ("gen_id", "missing_reason")}
                for e in ENDS
            },
            "Score rubric provenance",
        )
        rules = [gens[t, a, e]["rule"] for e in ENDS if gens[t, a, e]["rule"]]
        if not rules:
            require(r["score_id"] is None, "Score without available rule")
            continue
        sp = {k: materials[t]["input"][k] for k in ("objective", "policy", "endpoints")}
        active = {z["endpoint"]: sp["endpoints"][z["endpoint"]] for z in rules}
        req = {
            "instruction": pre["JUDGE"] + " " + p["common_judge"],
            "input": {**sp, "endpoints": active},
            "rubric": rules,
            "queries": [queries[t]],
        }
        prepared("score", r["score_id"], req)
    sids = [(r["arm"], r["score_id"]) for r in scores.values()]
    compare_file_set("score", [i for _, i in sids if i])
    stage_lock("predictions")
    pred = unique(load("predictions.json"), ("task", "arm", "endpoint"))
    require(set(pred) == grid, "Prediction denominator")
    for (t, a, e), r in pred.items():
        slot = scores[t, a]
        source = gens[t, a, e]
        sid = slot["score_id"]
        out = raw_output("score", sid)
        require(
            r["query"] == "Q1"
            and r["score_id"] == sid
            and r["gen_id"] == source["gen_id"],
            "Prediction lineage",
        )
        js = {} if out is None else {j["endpoint"]: j for j in out["judgments"]}
        if out is not None:
            active = {ep for ep in ENDS if gens[t, a, ep]["rule"]}
            require(
                len(out["judgments"]) == len(js) and set(js) == active,
                "Incomplete score response",
            )
        if e in js:
            j = js[e]
            require(
                j["query"] == "current"
                and j["state"] in ("satisfied", "violated", "unknown", "not_applicable")
                and set(j["evidence"]) <= {e[0] for e in queries[t]["events"]}
                and all(r[k] == j[k] for k in ("state", "reason", "evidence"))
                and r["missing_reason"] is None,
                "Prediction or evidence differs",
            )
        else:
            require(
                r["state"] is None
                and r["reason"] is None
                and not r["evidence"]
                and r["missing_reason"],
                "Missing prediction not explicit",
            )
    scost = costs("score", sids)
    public = load("costs.json")
    require(
        public["generation"] == gcost
        and public["score"] == scost
        and public["support_processing"] == load("support_material/costs.json"),
        "Accounting differs",
    )
    report.update(
        all_four_arms_have_same_active_endpoint_context=sum(
            len({tuple(e for e in ENDS if gens[t, a, e]["rule"]) for a in ARM}) == 1
            for t in tasks
        ),
        all_four_arms_have_complete_CR_context=sum(
            all(gens[t, a, e]["rule"] for a in ARM for e in ENDS) for t in tasks
        ),
        identical_same_pair_and_coverage_scores=sum(
            scores[t, "same_pair"]["score_id"] == scores[t, "coverage"]["score_id"]
            for t in tasks
        ),
        witness_scope="Only cited evidence address existence is checked. Correct adjudication is a separate analysis.",
        logical_scoring_slots=len(scores),
        unique_scoring_requests=len({i for _, i in sids if i}),
        prediction_cells=len(pred),
        missing_predictions=sum(r["state"] is None for r in pred.values()),
        score_physical_counts=scost["physical_union"]["counts"],
        query_bytes_in_main_cost_report=bool(public.get("query_material")),
        generation_tokens=gcost["physical_union"]["observed_usage_sum"],
        score_tokens=scost["physical_union"]["observed_usage_sum"],
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["gen", "final"], default="gen")
    print(json.dumps(audit(parser.parse_args().phase), sort_keys=True, indent=2))
