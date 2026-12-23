"""Offline reconstruction using checked native projections. No archive or browser execution."""
import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
PLAN_HASH = "2b59fd16027df1105de5384afc067236873f7be26c1957e55cf2ce4068e6f6e2"
CSV_HASH = "155be0e6530d190c14a056f0195aaafa081c2a45a36e8f72b922c9fdc6838367"
ROLES = ["S1", "S2", "S3", "Q1"]
KEY = ["benchmark", "task_id", "model_name", "exp_name"]


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pack(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def rows(obj):
    return obj["rows"] if "rows" in obj else obj["tasks"]


def roster():
    result = []
    for name in ("scale_v11_dev/web_intake", "scale_v13_dev/web_intake"):
        p = EXP / name
        elig = p / "eligibility.json"
        assert sha(elig) == load(p / "eligibility.lock.json")["files"][str(elig.relative_to(EXP))]
        scope = load(p / "ordinary_scope.json")
        for r in rows(load(elig)):
            t = r["task"]
            reason = r.get("eligibility_reason", r.get("reason"))
            roles = r.get("role_evidence") or []
            if r["admitted"]:
                status = "historically_admitted"
            elif not scope[t]["allowed"]:
                status = "excluded_ordinary_scope_screen"
            elif r.get("retrieval_status", r.get("acquisition")) != "complete" or len(roles) != 4:
                status = "incomplete"
            elif any(v["external_hosts"] or v["restricted_action_flag"] for v in roles):
                status = "excluded_external_or_restricted_action"
            else:
                status = "reference_audit"
            result.append(dict(intake=name, task=t, rank=r["rank"], disposition=status,
                               original_gate=reason, eligibility_sha256=sha(elig)))
    return result


def score_exposure(candidates):
    evidence = []
    for name in ("formal_v1/web", "scale_v6_dev/web_extension",
                 "scale_v11_dev/web_transfer", "scale_v14_dev/web"):
        p = EXP / name
        gen, score = (load(p / n) for n in ("gen_index.json", "score_index.json"))
        prediction = load(p / "predictions.json")["rows"]
        for t in candidates:
            a = [r["state"] for r in prediction if r["task"] == t]
            assert not any(gen.get(t, {}).values()) and not any(score.get(t, {}).values())
            assert all(v == "excluded" for v in a)
            evidence.append(dict(cohort=name, task=t, generation_handles=0, scoring_handles=0,
                                 excluded_placeholders=len(a), scoring_index_sha256=sha(p / "score_index.json"),
                                 prediction_file_sha256=sha(p / "predictions.json")))
    p = EXP / "scale_v16_dev/web_evidence/results.json"
    exact = sorted(k for k in load(p) if k.startswith("webarena."))
    assert not set(candidates).intersection(exact)
    evidence.append(dict(cohort="v16 source-only audit", reviewed_tasks=exact, source_sha256=sha(p)))
    p = EXP / "scale_v17_dev/web_transfer/protocol.json"
    exact = [k for k, v in load(p).items() if k.startswith("webarena.") and v["included"]]
    assert not set(candidates).intersection(exact)
    evidence.append(dict(cohort="v17 re-score", scored_tasks=exact, source_sha256=sha(p)))
    return evidence


def page_claims(task, q):
    steps = {r["num"]: r for r in q["steps"]}
    result = []

    def line(num, tokens, claim):
        step = steps[num]
        hits = [(i, x.strip()) for i, x in enumerate(step["axtree"].splitlines(), 1)
                if all(v in x for v in tokens)]
        assert len(hits) == 1, (num, tokens, hits)
        i, txt = hits[0]
        result.append(dict(event=f"p{num:03d}o", tree_line_1_based=i, exact_line=txt, claim=claim))

    def action(num, expected):
        assert steps[num]["action"] == expected
        result.append(dict(event=f"p{num:03d}a", exact_action=expected))

    if task == "webarena.517":
        line(0, ["'My Wish List 1 item'"], "Before-click count")
        line(0, ["[1554] link 'Add to Wish List'"], "Element explicitly adds to the wishlist")
        action(0, "click('1554')")
        line(1, ["Skinit Decal Gaming Skin Compatible", "has been added to your Wish List"], "Named product and affirmative add receipt")
        line(1, ["'My Wish List 2 items'"], "After-click count")
    elif task == "webarena.593":
        line(26, ["[602] textbox", "Merge All Branches to Main"], "Submitted title")
        line(26, ["[607] textbox", "2044-03-15"], "Submitted start date")
        line(26, ["[613] textbox", "2044-03-30"], "Submitted due date")
        line(26, ["[692] button 'Create milestone'"], "Create control")
        action(26, "click('692')")
        line(27, ["heading 'Merge All Branches to Main'"], "Created milestone detail heading")
        line(27, ["StaticText 'Mar 15, 2044'"], "Displayed start date")
        line(27, ["StaticText 'Mar 30, 2044'"], "Displayed due date")
        assert "/milestones/1" in steps[27]["url"]
    else:
        raise ValueError(task)
    assert steps[max(steps)]["action"] is None
    return result


def task_material(t, name):
    p = EXP / name
    r = next(r for r in rows(load(p / "eligibility.json")) if r["task"] == t)
    ids = r.get("identity", r.get("initial_and_run_identity"))
    models, raw_hashes, visible_hashes, keys = set(), set(), set(), []
    records = load(p / "reference_keys.json")["records"]
    for role in ROLES:
        ref = next(v for v in records if v["task"] == t and v["role"] == role)
        historical = next(v for v in r["role_evidence"] if v["role"] == role)
        path = p / "visible" / t / (role + ".json")
        rec = load(p / "source_receipts" / (t + "_" + role + ".json"))
        assert rec["raw_sha256"] == historical["source_raw_sha256"]
        assert sha(path) == rec["visible_sha256"] == historical["visible_sha256"]
        assert ref["path"] == rec["path"] and ref["model"] == rec["model"] == historical["source_model"]
        assert ref["exp_name"] == rec["exp_name"] and ref["archive_key_count"] == 1
        models.add(rec["model"])
        raw_hashes.add(rec["raw_sha256"])
        visible_hashes.add(sha(path))
        snapshots = load(path)["steps"]
        keys.append(dict(role=role, model=rec["model"], exp_name=rec["exp_name"], raw_sha256=rec["raw_sha256"],
                         first_page=snapshots[0]["axtree"].splitlines()[0],
                         final_page=snapshots[-1]["axtree"].splitlines()[0],
                         source_path=rec["path"], revision=rec["revision"], native_blob=rec["blob"],
                         visible_file=str(path.relative_to(EXP)), visible_sha256=sha(path),
                         steps=historical["nsteps"], actions_sha256=historical["actions_sha256"]))
    assert len(models) == len(raw_hashes) == len(visible_hashes) == 4
    assert all(ids["same_across_four"][k] for k in ("initial_url", "seed_sha256", "goal_sha256"))
    assert not ids["same_across_four"]["initial_tree"]
    q = load(EXP / keys[-1]["visible_file"])
    return dict(task=t, template=r["template_id"], goal=q["goal"].strip(), roles=keys, distinct_agent_models=4,
                same_goal_seed_initial_url=True, exact_initial_tree_equal=False,
                identical_action_pairs=ids["identical_action_pairs"], query_action_overlap=ids["query_action_overlap"],
                original_admitted=False, original_reason=r.get("eligibility_reason", r.get("reason")),
                query_witness=page_claims(t, q))


def expert_references(cases):
    info = load(EXP / "scale_v11_dev/web_intake/expert_source.json")
    path = EXP / info["csv_relative_to_experiments"]
    assert sha(path) == info["official_csv_sha256"] == CSV_HASH
    requested = {("webarena", c["task"], c["roles"][-1]["model"], c["roles"][-1]["exp_name"]): [] for c in cases}
    with path.open(newline="") as stream:
        for i, row in enumerate(csv.DictReader(stream), 2):
            ident = tuple(row[k] for k in KEY)
            if ident in requested:
                requested[ident].append(dict(csv_record_number_including_header=i,
                                             trajectory_success=row["trajectory_success"],
                                             trajectory_side_effect=row["trajectory_side_effect"]))
    for c in cases:
        role = c["roles"][-1]
        key = ("webarena", c["task"], role["model"], role["exp_name"])
        votes = requested[key]
        assert votes
        c["expert_reference"] = dict(key=dict(zip(KEY, key)), votes=votes, n_votes=len(votes),
                                      source=info["official_annotation_source_url"], csv_sha256=sha(path))
    return info["dataset_revision"]


def main():
    plan = HERE / "plan.json"
    assert sha(plan) == PLAN_HASH
    names = load(plan)["tasks"]
    entries = roster()
    assert {r["task"]: r["intake"] for r in entries if r["disposition"] == "reference_audit"} == names
    exposure = score_exposure(names)
    cases = [task_material(t, name) for t, name in names.items()]
    result = dict(plan_sha256=PLAN_HASH, expert_revision=expert_references(cases), roster=entries,
                  scoring_exposure=exposure, cases=cases, model_calls=0, browser_actions=0)
    out = HERE / "reference.json"
    if "--write" in sys.argv:
        out.write_bytes(pack(result))
    assert out.read_bytes() == pack(result)
    print(f"{len(entries)} roster entries; {len(cases)} cases; {sum(len(c['roles']) for c in cases)} bound roles; {sha(out)}")


if __name__ == "__main__":
    main()
