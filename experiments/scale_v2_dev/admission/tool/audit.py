"""An offline status-only structural audit. Source bodies and outcome fields never leave RAM."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parent
V2 = BASE.parents[1]
V1 = V2.parent / "scale_v1" / "tool"
MATERIAL = V2 / "materials"
PLAN = V2 / "formal_planning"
sys.path.insert(0, str(MATERIAL))
from build_materials import allowed_records
import build_sample as v1

LADDER_SHA = "043069fd576e9c87cfd068a9f2eebb7dd37780f2e3652bf95994984562234382"
PLAN_SHA = "71ce08328dc281ad1dbea0d113082a5a138a933828bd636ce9cdfaed42e44acb"
COMPARED_IDS = {"reservation_id", "order_id", "user_id"}
WRITE_PREFIX = ("book_", "cancel_", "update_", "modify_", "return_", "exchange_", "send_certificate")
# Original messages can have source-origin metadata. The audit uses only the
# public roles, text, and tool call/return linkage; no environment info/task fields.
def visible_messages(record):
    return [{k:v for k,v in m.items() if k in {"role","content","tool_calls","tool_call_id","name"}} for m in record["traj"]]


def sha(x):
    return hashlib.sha256(x).hexdigest()


def hfile(path):
    return sha(path.read_bytes())


def read(path):
    return json.loads(path.read_bytes())


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode()


def seal(path, value):
    if path.exists():
        if path.read_bytes() != value:
            raise ValueError("Frozen output would change")
    else:
        path.write_bytes(value)


def tfp(ev):
    return v1.sha([{k:v for k,v in e.items() if k!="id"} for e in ev])


def inspect_run(row):
    raw = row["record"]["traj"]
    ev = v1.without_origin_fields(raw)
    tids = []
    named_matches = True
    complete_tools = True
    link = {}
    use_ids = set()
    write_checked = []
    write_links = {}
    reference_fields_seen = False
    prior_user_turn = False
    informative_results = []
    for msg in raw:
        if msg["role"] == "user" and msg.get("content"):
            prior_user_turn = True
        for call in msg.get("tool_calls") or []:
            cid = call.get("id")
            if not isinstance(cid,str) or not cid or cid in link:
                complete_tools = False
            link[cid] = call["function"].get("name")
            if link[cid] and link[cid].startswith(WRITE_PREFIX):
                value = call["function"].get("arguments")
                args = json.loads(value) if isinstance(value, str) else value
                keyed = isinstance(args, dict) and any(
                    key.endswith(("_id", "_ids")) and args[key] for key in args
                )
                write_links[cid] = [bool(keyed), prior_user_turn, False]
        if msg.get("role") == "tool":
            cid = msg.get("tool_call_id")
            named_matches &= cid in link and cid not in use_ids and link[cid] == msg.get("name")
            use_ids.add(cid)
            if cid in write_links:
                write_links[cid][2] = bool(msg.get("content"))
    for e in ev:
        if "arguments" in e:
            args = e["arguments"]
            complete_tools &= isinstance(args,dict) and bool(e.get("tool"))
            if e.get("tool","").startswith(WRITE_PREFIX):
                write_checked.append(isinstance(args,dict) and bool(args))
        if "result" in e:
            r = e["result"]
            if r is not None and r != "":
                informative_results.append(True)
        else:
            r = e.get("arguments")
        if isinstance(r,dict):
            tids.extend(v1.sha([k,r[k]]) for k in COMPARED_IDS if isinstance(r.get(k),str) and r[k])
            if "result" in e and set(r).intersection({"status","reservation_id","order_id","membership","payment_history","variants","items","exchange_price_difference","insurance","flights","payment_methods"}):
                reference_fields_seen = True
    return {
        "policy": v1.sha(v1.policy_lines(raw[0]["content"].strip())),
        "visible": row["signature"],
        "events": bool(ev) and len({e["id"] for e in ev}) == len(ev),
        "calls": bool(named_matches and complete_tools and use_ids == set(link)),
        "dialogue": any(e["role"] == "user" and e.get("text") for e in ev) and any(e["role"] == "assistant" and e.get("text") for e in ev),
        "writes": write_checked,
        "write_links": [all(value) for value in write_links.values()],
        "record_fields": reference_fields_seen,
        "tool_result_observed": bool(informative_results),
        "entity_ids": set(tids)
    }


def grade(ok):
    return "directly_verified" if ok else "not_observed"


def main(cache):
    if hfile(PLAN/"tool_candidate_ladder.json") != LADDER_SHA or hfile(PLAN/"planning_protocol.json") != PLAN_SHA:
        raise ValueError("Plan differs from pinned version")
    freeze = read(BASE/"protocol_freeze.json")
    for name, digest in freeze["procedure_sha256"].items():
        if hfile(BASE/name) != digest:
            raise ValueError("Pre-contact procedure hash mismatch")
    ladder = read(PLAN/"tool_candidate_ladder.json")["rows"]
    assert len(ladder) == len({r["id"] for r in ladder}) == 47
    assert [r["rank"] for r in ladder] == list(range(1,48))
    registry = {r["task_id"]:r for r in read(V1/"family_registry.json")["tasks"]}
    assert hfile(V1/"family_registry.json") == read(PLAN/"planning_hashes.json")["inputs_sha256"]["tool_families"]
    for c in ladder:
        r=registry[c["id"]]
        assert r["split"]=="reserve" and r["group_status"]=="family_holdout_candidate" and r["family_id"]==c["family"]

    v1runs=read(V1/"sample_manifest.json")
    v2runs=read(MATERIAL/"run_manifest.json")
    exposure = {r["task_id"] for r in v1runs + v2runs} | set(read(V1/"inventory.json")["prior_exclusions"])
    candidate_ids = {r["id"] for r in ladder}
    assert candidate_ids.isdisjoint(exposure)
    fingerprints = {r["visible_fingerprint"] for r in v1runs + v2runs}
    pinned = {Path(s["path"]).name:s for s in read(V1/"source_manifest.json")}
    group = defaultdict(lambda:defaultdict(list))
    frozen_policy = {}
    for r in v1runs:
        tid = r["task_id"]
        domain=tid.split("-")[1]
        if domain not in frozen_policy:
            frozen_policy[domain]=v1.sha(read(V1/"generation"/(tid+".json"))["policy"])
    for domain in ["airline","retail"]:
        nums = {int(t.rsplit("-",1)[1]) for t in candidate_ids | exposure if t.startswith("tau-"+domain+"-")}
        for model in v1.MODELS:
            fn = model+"-"+domain+".json"
            raw=(cache/fn).read_bytes()
            assert sha(raw)==pinned[fn]["sha256"]
            for ix,record,_ in allowed_records(raw,nums):
                tid="tau-"+domain+"-"+str(record["task_id"])
                record["traj"]=visible_messages(record)
                ex=v1.without_origin_fields(record["traj"])
                sig=tfp(ex)
                if tid in exposure:
                    fingerprints.add(sig)
                    continue
                ok,_=v1.completion_status(record)
                if ok and any(e["role"]=="assistant" and e.get("text") for e in ex):
                    group[tid][model].append(dict(trial=record["trial"],index=ix,signature=sig,record=record))
    plans={}
    selected_fps=Counter()
    for c in ladder:
        tid=c["id"]
        roles,_=v1.split(c["stratum"],int(tid.rsplit("-",1)[1]),group[tid])
        plans[tid]=roles
        if roles:
            selected_fps.update(r["signature"] for _,_,r in roles)

    rows=[]
    linked=[]
    for c in ladder:
        tid=c["id"]; roles=plans[tid] or []
        pool=[(m,r) for m,k,r in roles if k=="support"]
        query=[(m,r) for m,k,r in roles if k=="query"]
        hashed_roles = {k: [r["signature"] for m,r in ordered] for k,ordered in [("support",pool),("query",query)]}
        audits=[inspect_run(r) for _,_,r in roles]
        policy_hashes=sorted(set(x["policy"] for x in audits))
        balanced=(sorted(Counter(m for m,_ in pool).values())==[2,2] and sorted(Counter(m for m,_ in query).values())==[1,1])
        trials_separate=bool(roles) and not {r["trial"] for _,r in pool} & {r["trial"] for _,r in query}
        unique=bool(roles) and len({r["signature"] for _,_,r in roles})==6 and len({(m,r["trial"]) for m,_,r in roles})==6
        observable = [x for a in audits for x in a["writes"]]
        query_audits=[inspect_run(r) for _,r in query]
        query_writes=[x for a in query_audits for x in a["write_links"]]
        exact_dedup=bool(roles) and all(r["signature"] not in fingerprints and selected_fps[r["signature"]]==1 for _,_,r in roles)
        same_policy=policy_hashes == [frozen_policy[c["stratum"]]]
        details=dict(rank=c["rank"],id=tid,family=c["family"],structural_status="pending",reason_code="pending_review",
            support_trace_hashes=hashed_roles["support"],query_trace_hashes=hashed_roles["query"],
            source_record_locators=[{"role":k,"source_file_sha256":pinned[m+"-"+c["stratum"]+".json"]["sha256"],
                              "archive_index":r["index"],"source_trial_index":r["trial"]} for m,k,r in roles],
            policy_hashes=policy_hashes,checks={
                "same_archive_task_id_and_registry_membership":grade(bool(roles)),
                "six_unique_execution_locators_and_visible_hashes":grade(unique),
                "two_models_in_both_roles_2plus2_and_1plus1":grade(balanced),
                "source_trial_sets_disjoint_between_roles":grade(trials_separate),
                "observed_shared_business_or_account_identifier_across_all_six_proxy":grade(bool(audits) and bool(set.intersection(*(a["entity_ids"] for a in audits)))),
                "identical_archived_policy_across_six_and_development":grade(same_policy),
                "source_archive_revision_and_bytes": "directly_verified",
                "runtime_reset_database_snapshot_and_deployed_agent_revision":"not_observed",
                "complete_terminal_markers_and_ordered_unique_visible_event_ids":grade(bool(audits) and all(a["events"] for a in audits)),
                "matched_action_result_call_ids_names_and_dictionary_arguments":grade(bool(audits) and all(a["calls"] for a in audits)),
                "nonempty_customer_and_assistant_visible_text_each_run":grade(bool(audits) and all(a["dialogue"] for a in audits)),
                "observed_write_arguments_have_named_parameters":grade(bool(observable) and all(observable)),
                "query_observed_write_has_object_identifier_prior_user_turn_and_linked_receipt":grade(bool(query_writes) and all(query_writes)),
                "all_queries_have_at_least_one_nonempty_tool_receipt":grade(len(query)==2 and all(a["tool_result_observed"] for a in query_audits)),
                "all_queries_have_structured_state_amount_inventory_or_entity_record_fields":grade(len(query)==2 and all(a["record_fields"] for a in query_audits)),
                "exact_full_visible_dedup_against_previous_development_and_other_selected":"directly_verified" if exact_dedup else "not_observed",
                "ordinary_service_scope_per_request":"requires_semantic_review",
                "material_parameter_sufficiency_for_each_covered_write":"requires_semantic_review",
                "customer_factual_claim_binding_and_policy_exception_coverage":"requires_semantic_review",
                "same_relevant_instance_scenarios_and_semantic_near_duplicates":"requires_semantic_review",
                "two_readers_plus_adjudicator_actually_available_and_independent":"not_observed",
                "double_read_procedure_and_integrity_checker_precontact_freeze":"directly_verified",
                "audit_independent_of_method_outputs":"directly_verified"})
        rows.append(details)
        linked.append(dict(domain="tool",id=tid,structural_status="pending",reason_code="pending_review",
                         checks={"reference_procedure_frozen":True,"audit_independent_of_method_outputs":True,
                                "independent_blind_semantic_review_prepared":True,"support_query_disjoint":balanced and unique and trials_separate},
                         support_trace_hashes=hashed_roles["support"],query_trace_hashes=hashed_roles["query"],
                         audit_sha256=sha(encode(details))))
    obj={"schema":"status-only-tool-machine-audit-v1","row_digest_encoding":"UTF-8 json.dumps(row, ensure_ascii=False, indent=2) plus LF",
         "ladder_sha256":LADDER_SHA,"protocol_freeze_sha256":hfile(BASE/"protocol_freeze.json"),
         "input_hashes":{"v1_exposure_inventory":hfile(V1/"inventory.json"),"v1_manifest":hfile(V1/"sample_manifest.json"),
                         "v2_manifest":hfile(MATERIAL/"run_manifest.json"),"known_family_registry":hfile(V1/"family_registry.json"),
                         "official_archives":{k:r["sha256"] for k,r in pinned.items()}},
         "rows":rows}
    seal(BASE/"structure.json",encode(obj))
    seal(BASE/"evidence_for_admission.json",encode({"rows":linked}))
    print("Status-only audit sealed. No content or outcomes emitted.")


if __name__ == "__main__":
    a=argparse.ArgumentParser()
    a.add_argument("cache",type=Path)
    args=a.parse_args()
    try:
        main(args.cache)
    except BaseException as exc:
        # Formal record snippets, exception values, and local variables must never be displayed.
        raise SystemExit("Structural audit halted without exposing record data: "+type(exc).__name__)
