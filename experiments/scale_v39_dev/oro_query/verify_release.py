"""Rebuild role bindings and byte counts from released Query-only material. No database or models."""
from collections import Counter
import argparse
import hashlib
import project as p

ROOT_DIGEST = "6b2c7aad976c76ddeb74c1ded4964ceb5af6272f6f97338f9da2e13c54150987"

def run(seal):
    root = p.STUDY / "admission.lock.json"
    p.need(p.sha(root) == ROOT_DIGEST, "Root admission changed")
    roster = p.read(p.STUDY / "roster.json")["tasks"]
    canonical = p.roster()
    p.need(len(roster) == len(canonical) == 19, "Wrong release roster")
    mat, whole, tables, spec, instruction = p.api()
    files = [p.HERE/"compiler.lock.json", p.HERE/"project.py", p.HERE/"verify_release.py",
             root, p.STUDY/"roster.json"]
    rows = []
    directories = ("admission", "native", "scoring")
    taskids = {r["task"] for r in roster}
    for role in directories:
        p.need({f.stem for f in (p.HERE/role).glob("*.json")} <= taskids, "Unregistered body output")
    for r in roster:
        task = r["task"]
        source = canonical[task]
        q = p.identity(r["held_out_query"])
        p.need(q == source["Q1"] and source["support_identity_digest"] ==
               p.digest([p.identity(w) for w in r["support_pool"]]), "Role registry mismatch")
        status, native, scoring = [p.HERE/n/(task+".json") for n in directories]
        files.append(status)
        a = p.read(status)
        p.need(a["task"] == task and a["query"] == q["episode"] and a["registered_role"] == "Q1"
               and a["root_lock"] == ROOT_DIGEST, "Wrong released identity")
        if a["status"] != "ready":
            p.need(not native.exists() and not scoring.exists(), "Partial release")
            rows.append(a)
            continue
        files.extend([native, scoring])
        p.need(a["native_sha256"] == p.sha(native) and a["table_sha256"] == p.sha(scoring),
               "Released record differs")
        doc = p.read(native)
        audit = a["projection_audit"]
        ev = doc["events"]
        p.need(doc["source_binding"]["identity"] == q and doc["query"] == q["episode"] and
               doc["task"] == task and doc["visible_sha256"] == p.digest(ev), "Native source binding")
        p.need(doc["source_binding"]["publisher_task_row_sha256"] == source["publisher_binding"]["role_source_row_sha256"]
               and audit["first_user_sha256"] == p.digest(doc["objective"]), "Objective or task binding")
        users = [(i,b) for i,s,b in ev if s=="user"]
        calls = {i:b for i,s,b in ev if s=="assistant" and isinstance(b,dict)}
        receipts = [(i,b) for i,s,b in ev if s=="tool"]
        p.need(users[0] == (audit["first_user_event"], doc["objective"]) and
               p.digest([b for i,b in users]) == audit["all_user_turns_sha256"], "Changed public dialogue")
        p.need(len(calls) == len(receipts) == len(set(b["for"] for _,b in receipts))
               == audit["linked_receipt_count"] == audit["linked_call_count"] and
               all(calls[b["for"]]["tool"] == b["tool"] for _,b in receipts), "Native call/receipt linkage")
        full,common,table,om,restored=p.views(ev,mat,whole,tables)
        p.need(p.wire(table)==p.wire(p.read(scoring)) and len(ev)==audit["visible_event_count"]
               and hashlib.sha256(p.wire(common).encode()).hexdigest()==a["restored_common_wire_sha256"]
               and om == a["base_catalog_omissions"] and restored == a["restored_compare_events"], "Encoding drift")
        for k,view in (("raw_allowed_view",full),("v30_common_view",common),("v31_table",table)):
            p.need(a[k]==p.measure(view,spec,instruction),"Complete prompt overhead drift")
        rows.append(a)
    ready=[a for a in rows if a["status"]=="ready"]
    summary={"root_sha256":ROOT_DIGEST,"canonical_order":[x["task"] for x in rows],
             "registered":len(rows),"ready":len(ready),"status":dict(Counter(x["status"] for x in rows)),
             "zero_rubric_byte_checks":{}, "actual_scoring_budget_status":"pending concrete rubrics",
             "models_called":0,"other_source_role_bodies_read":0,"official_eval_columns_read":0,
             "archive_access":"Only 19 environment identities and allowed step columns parsed. Reading shared on-disk Parquet and its SHA may process bytes of other rows.",
             "row_completion_scope":"Published environment track read to end and call/receipt links closed. Terminal operation does not establish user goal or successful payment."}
    for k in ("raw_allowed_view","v30_common_view","v31_table"):
        sizes=[x[k]["empty_rubric_prompt_bytes"] for x in ready]
        summary["zero_rubric_byte_checks"][k]={"count":len(sizes),"fit_count":sum(x<=p.LIMIT for x in sizes),
                                               "min_bytes":min(sizes,default=None),"max_bytes":max(sizes,default=None)}
    for k in ("visible_event_count","linked_call_count","linked_receipt_count","published_environment_steps",
              "eventless_steps","step_number_gaps","native_response_fields_withheld"):
        summary[k]=sum(x["projection_audit"][k] for x in ready)
    summary["tasks_with_hidden_or_rating_shaped_nested_fields_withheld"]=sum(bool(x["projection_audit"]["native_response_fields_withheld"]) for x in ready)
    summary["distinct_public_first_user_fingerprints"]=len({x["projection_audit"]["first_user_sha256"] for x in ready})
    summary["last_event_is_terminal_operation_receipt_tasks"]=sum(x["projection_audit"]["literal_last_event_is_terminal_operation_receipt"] for x in ready)
    summary["historical_search_filter_omitted_rows"]=sum(sum(x["final_search_filter_censored_rows"].values()) for x in ready)
    summary["tasks_with_historical_search_filter_omissions"]=sum(any(x["final_search_filter_censored_rows"].values()) for x in ready)
    summary["restored_compare_events"] = sum(len(x["restored_compare_events"]) for x in ready)
    summary["final_table_reference"]="Exactly reverses the v30 common view, which restores all comparison row contents and retains its original search/filter omissions. Full allowed native evidence is separately preserved."
    sp=p.HERE/"summary.json"
    if seal:
        p.emit(sp,summary)
    p.need(p.read(sp)==summary, "Release summary changed")
    files.append(sp)
    lock={"files":{str(f.relative_to(p.REPO)):p.sha(f) for f in sorted(set(files))},
          "bound_root_sha256":ROOT_DIGEST,"admission_order":summary["canonical_order"],
          "schema":"native/<task>.json is the permitted Q-only source. scoring/<task>.json is the complete table object."}
    path=p.HERE/"delivery.lock.json"
    if seal:
        p.emit(path,lock)
    p.need(p.read(path)==lock,"Delivery lock differs")
    print("PASS",len(ready),"/",len(rows),"Query records",p.sha(path))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seal",action="store_true")
    run(parser.parse_args().seal)
