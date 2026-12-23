"""Read frozen role metadata plus publisher configuration and run-ID indices only."""
from pathlib import Path
from collections import Counter
from hashlib import sha256
from itertools import chain
import json, sys
import duckdb

P = Path(__file__).resolve().parent
E = P.parents[1]
CACHE = Path("/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work")
sys.path.insert(0, str(E / "scale_v2_dev/source_expansion"))
from project_json import Document

H = lambda b: sha256(b).hexdigest()
J = lambda p: json.loads(p.read_bytes())
inputs = {}


def get(name):
    p = E / name
    inputs[name] = H(p.read_bytes())
    return J(p)


def h(x):
    return H(json.dumps(x, sort_keys=True, separators=(",", ":")).encode())


def freq(x):
    return dict(sorted(Counter(x).items(), key=lambda p: str(p[0])))


def put(name, x):
    p = P / name
    b = (json.dumps(x, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    if p.exists():
        assert p.read_bytes() == b, p
    else:
        p.write_bytes(b)


def files_at(root, manifest, chosen):
    for n in chosen:
        f = next(r for r in manifest["files"] if r["path"] == n)
        assert H((root / n).read_bytes()) == f["sha256"]


def check_lock(lock, targets, prefix=""):
    for name, digest in targets.items():
        assert lock[prefix + name] == digest, name


def main():
    airfile = "scale_v24_dev/cross_source/airline/roster.json"
    catfile = "scale_v14_dev/goalshift_admission/catalog.json"
    v24 = get("scale_v24_dev/cross_source/registration.lock.json")
    a = get(airfile)
    c = get(catfile)
    assert all(inputs[k] == v24[k] for k in (airfile, catfile))
    r = set(a["remaining"])
    assert len(r) == 24
    old12 = get("scale_v24_dev/formal_feasibility/results.json")["capacity"][
        "AgentChangeBench"
    ]
    prior = set(chain(*old12["registered_by_release"].values()))
    assert len(prior) == 29 and not r & prior
    candidates = {
        v["task"]: v
        for v in c["eligible_structural_candidates"]
        if v["domain"] == "airline"
    }
    assert r | prior == set(candidates)
    source = get("scale_v14_dev/goalshift_admission/source_manifest.json")
    acache = CACHE / "v14-goalshift-public"
    df = "data/tau2/domains/airline/tasks_new.json"
    files_at(acache, source, [df])
    raw = (acache / df).read_bytes()
    doc = Document(raw)
    bytask = {}
    subjects = {}
    booking = {}
    # Parse public standalone task ID plus type/key shapes and digests of initial_state. Opaque identity spans for collision counts only.
    for st, _ in doc.array((0, len(raw))):
        f = doc.fields(st)
        task = doc.scalar(f["id"])
        if task not in r | prior:
            continue
        init = doc.fields(f["initial_state"][0])
        cfg = doc.fields(init["initialization_data"][0])
        u = doc.fields(cfg["user_data"][0])
        assert raw[slice(*cfg["agent_data"])].strip() == b"null"
        assert not list(doc.array(init["initialization_actions"])) and not list(
            doc.array(init["message_history"])
        )
        uid = raw[slice(*u["user_id"])].strip()
        rid = (
            raw[slice(*u["reservation_id"])].strip()
            if "reservation_id" in u
            else b"null"
        )
        subjects[task] = uid
        booking[task] = (uid, rid)
        bytask[task] = H(raw[slice(*f["initial_state"])])
    runtime = get("scale_v15_dev/goalshift/expanded_support.json")[
        "environment_object_hashes_by_commit"
    ]
    load = J(P / "airline_loader_receipt.json")
    db = "data/tau2/domains/airline/db.json"
    irows = []
    for t in sorted(r):
        x = candidates[t]
        s = x["model_heldout_pool"]
        q = x["model_heldout_query"]
        roles = s + [q]
        assert len(set(z["scene_sha256"] for z in roles)) == 1 and all(
            z["policy_sha256"] == x["policy_sha256"] for z in roles
        )
        assert len({v["visible_sha256"] for v in roles}) == len(roles) and len(
            {v["record_id"] for v in roles}
        ) == len(roles)
        assert len(set(z["runtime_git_commit"] for z in roles) - set(runtime)) == 0
        irows.append(
            {
                "task": t,
                "supports": len(s),
                "distinct_support_models": len({v["agent"] for v in s}),
                "query": 1,
                "query_source_model_disjoint": q["agent"]
                not in {v["agent"] for v in s},
                "initial_state_spec_bytes_sha256": bytask[t],
                "embedded_scene_with_persona_sha256": q["scene_sha256"],
                "goal_sequence_proxy": x["goal_sequence_sha256"],
                "shared_initial_user_with_used": subjects[t]
                in {subjects[k] for k in prior},
                "shared_initial_user_and_booking_with_used": booking[t]
                in {booking[k] for k in prior},
                "has_specific_booking": booking[t][1] != b"null",
            }
        )
    aproxy = {candidates[t]["goal_sequence_sha256"] for t in prior}
    commits = {
        v["runtime_git_commit"]
        for t in r
        for v in candidates[t]["model_heldout_pool"]
        + [candidates[t]["model_heldout_query"]]
    }
    assert commits <= set(load["all_registered_runtime_commits"])
    assert len({runtime[k][db] for k in commits}) == 1
    air = {
        "roles": irows,
        "count": len(r),
        "prior_exposed": len(prior),
        "support_count_hist": freq(v["supports"] for v in irows),
        "support_model_count_hist": freq(v["distinct_support_models"] for v in irows),
        "goal_sequence_proxies": len({v["goal_sequence_proxy"] for v in irows}),
        "proxies_unseen_in_used": len(
            {v["goal_sequence_proxy"] for v in irows} - aproxy
        ),
        "distinct_declared_initial_override_digests": len({bytask[t] for t in r}),
        "same_initial_override_as_used": sum(
            bytask[t] in {bytask[p] for p in prior} for t in r
        ),
        "distinct_opaque_initial_subject_ids": len({subjects[t] for t in r}),
        "subjects_shared_with_used_cases": sum(
            v["shared_initial_user_with_used"] for v in irows
        ),
        "exact_initial_user_and_booking_pairs_shared_with_used_cases": sum(
            v["shared_initial_user_and_booking_with_used"] for v in irows
        ),
        "fixed_config": {
            "source_task_file": df,
            "source_task_sha256": H(raw),
            "base_db_blob": runtime[next(iter(commits))][db],
            "loader_blob": load["git_blob"],
            "four_reported_runtime_commits": sorted(commits),
            "initial_agent_data_null_empty_initial_actions_and_message_history": len(
                irows
            ),
            "complete_loaded_state_per_run": "unobserved",
            "distinct_raw_state_digests_scope": "Publisher-declared initial user_data overrides, not 24 database snapshots.",
        },
    }
    oro = get("scale_v30_dev/oro_intake/roster.json")
    oreg = get("scale_v30_dev/oro_intake/registration.lock.json")[
        "files_relative_experiments"
    ]
    assert (
        inputs["scale_v30_dev/oro_intake/roster.json"]
        == oreg["scale_v30_dev/oro_intake/roster.json"]
    )
    r = set(oro["remaining_structure_only"])
    src = get("scale_v15_dev/oro/role_roster.json")
    assert (
        inputs["scale_v15_dev/oro/role_roster.json"]
        == oreg["scale_v15_dev/oro/role_roster.json"]
    )
    by = {x["task"]: x for x in src["tasks"]}
    old = set(oro["prior_exposed"]) | set(oro["source_order"])
    assert not old & r and set(by) == old | r and len(old) == 30 and len(r) == 19
    om = get("scale_v15_dev/oro/source_manifest.json")
    ocache = CACHE / "v15-oro"
    names = [
        "data/" + s + "/sample.parquet" for s in ["tasks", "episodes", "runs", "agents"]
    ]
    files_at(ocache, om, names + ["SCHEMA.md", "provenance/task-manifest.json"])
    mf = J(ocache / "provenance/task-manifest.json")
    con = duckdb.connect()
    con.execute("CREATE TABLE candidate(t VARCHAR)")
    con.executemany("insert into candidate values (?)", [(i,) for i in sorted(r)])
    # JSON selectors access just seed/epoch/contract_version, with no task payload, goal, gold, outcomes or trajectories returned.
    ids = con.execute(
        "SELECT t.task_id,t.family,t.pack_sha256,t.source_row_sha256,json_extract_string(t.task,'$.seed'),json_extract_string(t.task,'$.catalog_epoch'),json_extract_string(t.task,'$.contract_version') FROM read_parquet(?) t JOIN candidate x ON x.t=t.task_id",
        [str(ocache / names[0])],
    ).fetchall()
    assert len(ids) == len(r)
    idmap = {row[0]: row for row in ids}
    assert {w[2] for w in ids} == {mf["pack_sha256"]}
    sql = """SELECT e.episode_result_id, e.task_id, e.env_pack_sha256, e.eval_run_id, v.agent_version_id, a.agent_id, v.problem_suite_version FROM read_parquet(?) e JOIN candidate c ON c.t=e.task_id JOIN read_parquet(?) v ON e.eval_run_id=v.run_id AND e.env_pack_sha256=v.env_pack_sha256 JOIN read_parquet(?) a ON v.agent_version_id=a.agent_version_id"""
    ep = con.execute(sql, [str(ocache / s) for s in names[1:]]).fetchall()
    con.close()
    epmap = {l[0]: l for l in ep}
    assert len(epmap) == len(ep)
    orows = []
    for t in sorted(r):
        _, family, pack, rowhash, seed, epoch, contract = idmap[t]
        ss = by[t]["support_pool"]
        q = by[t]["held_out_query"]
        suites = set()
        roles = ss + [q]
        mods = [v["models_observed"] for v in roles]
        assert all(len(m) == 1 for m in mods) and len({m[0] for m in mods}) == len(
            roles
        )
        for v in roles:
            _, i, pk, run, version, agent, sv = epmap[v["episode"]]
            assert (i, pk, run, version, agent) == (
                t,
                pack,
                v["run_id"],
                v["agent_version"],
                v["agent"],
            )
            suites.add(sv)
        assert len(suites) == 1 and all(v is not None for v in [seed, epoch, contract])
        assert len({v["episode"] for v in roles}) == len(roles)
        orows.append(
            {
                "task": t,
                "recorded_family": family,
                "role_source_row_sha256": rowhash,
                "publisher_config_sha256": h([pack, t, seed, epoch, contract, rowhash]),
                "seed_sha256": h(seed),
                "epoch_sha256": h(epoch),
                "contract_sha256": h(contract),
                "suite_version": list(suites)[0],
                "support_count": len(ss),
                "distinct_support_models": len({m[0] for m in mods[:-1]}),
                "query_count": 1,
                "all_roles_match_dedicated_publisher_definition": True,
                "initial_snapshot_hash_by_episode": None,
            }
        )
    shopping = {
        "count": len(r),
        "prior_exposed": len(old),
        "rows": orows,
        "shared_publisher_env_pack": mf["pack_sha256"],
        "publisher_source_row_sha256_distinct": len({x[3] for x in ids}),
        "distinct_published_seed_values": len({x[4] for x in ids}),
        "distinct_catalog_epochs": len({x[5] for x in ids}),
        "distinct_contract_versions": len({x[6] for x in ids}),
        "published_seed_equals_numeric_task_suffix": sum(
            str(row[4]) == row[0].rsplit("-", 1)[-1] for row in ids
        ),
        "suite_versions": sorted({x["suite_version"] for x in orows}),
        "matched_registered_roles": sum(x["support_count"] + 1 for x in orows),
        "registered_model_count_hist": freq(
            x["distinct_support_models"] for x in orows
        ),
        "recorded_family_hist": freq(x["recorded_family"] for x in orows),
        "all_metadata_episode_rows_in_19": len(ep),
    }
    s = get("scale_v33_dev/state/roster.json")
    slock = get("scale_v33_dev/state/registration.lock.json")[
        "files_relative_experiments"
    ]
    assert (
        inputs["scale_v33_dev/state/roster.json"]
        == slock["scale_v33_dev/state/roster.json"]
    )
    bud = get("scale_v33_dev/state/exposure_and_budget.json")
    curr = set(s["protected_tasks"])
    assert set(bud["protected_metadata_only"]["tasks"]) == curr and len(curr) == 14
    sp = {x["task"]: x for x in s["all_candidate_tasks"]}
    rows = []
    for t in sorted(curr):
        v = sp[t]
        a = v["roles"]["support"]
        q = v["roles"]["query"]
        allr = a + q
        anchors = set.intersection(*(set(x["prior_read_sha256"]) for x in allr))
        assert (
            len({x["raw_sha256"] for x in allr})
            == len({x["visible_sha256"] for x in allr})
            == 10
            and len(anchors) == 1
        )
        rows.append(
            {
                "task": t,
                "prefix": v["prefix"],
                "fixture_blob": v["fixture_blob"],
                "task_blob": v["task_blob"],
                "support_roles": len(a),
                "support_model_count": len(set(x["model"] for x in a)),
                "queries": len(q),
                "distinct_query_trials_vs_supports": not set(
                    (x["submission"], x["trial"]) for x in q
                )
                & set((x["submission"], x["trial"]) for x in a),
                "first_user_hashes": len({x["first_user_sha256"] for x in allr}),
                "shared_prior_read_signatures": len(anchors),
            }
        )
    state = {
        "count": len(curr),
        "rows": rows,
        "prefixes": freq(x["prefix"] for x in rows),
        "distinct_fixture_blobs": len({x["fixture_blob"] for x in rows}),
        "fixture_blob_overlaps_with_6_v33": sum(
            x["fixture_blob"] in {sp[v]["fixture_blob"] for v in s["released_tasks"]}
            for x in rows
        ),
        "opening_utterance_hash_hist": freq(x["first_user_hashes"] for x in rows),
        "note": "One common pre-write object read per task; whole loaded simulator snapshot and seed independence unresolved. Both source models appear on both sides, using disjoint submission/trial records.",
    }
    f = get("scale_v35_dev/alfworld/roster.json")
    fx = get("scale_v35_dev/alfworld/exposure_and_budget.json")
    assert fx["protected_metadata_only"] == f["protected_no_body_access"]
    al = get("scale_v34_dev/alfworld_roster/role_reservations.json")
    reg = get("scale_v35_dev/alfworld/registration.lock.json")[
        "files_relative_experiments"
    ]
    assert (
        inputs["scale_v35_dev/alfworld/roster.json"]
        == reg["scale_v35_dev/alfworld/roster.json"]
    )
    assert (
        inputs["scale_v34_dev/alfworld_roster/role_reservations.json"]
        == get("scale_v34_dev/alfworld_roster/delivery.lock.json")["files"][
            "role_reservations.json"
        ]
    )
    roles = {(x["game"], x["seed"]): x for x in al["eligible_identity_records"]}
    prot = {(v["game"], v["seed"]) for v in f["protected_no_body_access"]}
    seen_classes = {v["game"] for v in f["tasks"]} | {
        al["source_task_previously_opened"]["game"]
    }
    assert len(prot) == 53
    ar = []
    for game, seed in sorted(prot):
        v = roles[game, seed]
        ss = v["support_pool"]
        q = v["query"]
        assert (
            len(ss) == 8
            and q["published_family"] not in {j["published_family"] for j in ss}
            and all(t["agent_type"] == q["agent_type"] == "zero-shot" for t in ss)
        )
        ar.append(
            {
                "game": game,
                "seed": seed,
                "class_previously_exposed": game in seen_classes,
                "supports": len(ss),
                "distinct_support_models": len({j["model"] for j in ss}),
                "distinct_publisher_support_families": len(
                    {j["published_family"] for j in ss}
                ),
                "query_count": 1,
            }
        )
    alf = {
        "count": len(prot),
        "rows": ar,
        "split": freq("Unseen" if x["game"].endswith("Unseen") else "Seen" for x in ar),
        "class_split_groups": len({v["game"] for v in ar}),
        "class_split_groups_unseen_vs_dev": len({v["game"] for v in ar} - seen_classes),
        "role_keys_in_unexposed_class_split_groups": sum(
            not v["class_previously_exposed"] for v in ar
        ),
        "publisher_support_family_count_hist": freq(
            v["distinct_publisher_support_families"] for v in ar
        ),
        "source_routes_lock_sha256": H(
            (
                E / "scale_v35_dev/alfworld/family_readiness/delivery.lock.json"
            ).read_bytes()
        ),
        "exact_historical_fixture_binding": None,
    }
    put(
        "inventory.json",
        {
            "scope": "Role and fixture metadata only. Unenrolled. No scoring, reference values, scenario instructions, protected actions, or actual initial observations were loaded. Source strata are separate.",
            "AgentChangeBench": air,
            "ORO": shopping,
            "STATE": state,
            "ALFWorld": alf,
            "inputs_sha256": inputs,
        },
    )
    print("Verified residuals:", *[len(v) for v in (irows, orows, rows, ar)])
    print("states", state["distinct_fixture_blobs"], state["prefixes"])
    print("air", {k: v for k, v in air.items() if k not in ["roles", "fixed_config"]})
    print("ORO", {k: v for k, v in shopping.items() if k != "rows"})
    print("ALF", {k: v for k, v in alf.items() if k != "rows"})


if __name__ == "__main__":
    main()
