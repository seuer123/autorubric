"""Local blind expansion. Original selector is reused with only a same-model pair filter."""
import hashlib
import inspect
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
OLD=HERE.with_name("airline_prospective")
sys.path.insert(0,str(OLD))
sys.dont_write_bytecode=True
import support as s
from project_json import TOKEN


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def write(name, v):
    (HERE/name).write_text(json.dumps(v, sort_keys=True, ensure_ascii=False, indent=2)+"\n")


def exact_selector():
    from pair_selector import select
    original = inspect.getsource(s.select)
    needle = '        assert ra["model"] != rb["model"]'
    replacement = '        if ra["model"] == rb["model"]:\n            continue'
    assert original.count(needle) == 1
    expanded = inspect.getsource(select)
    assert expanded == original.replace(needle, replacement)
    return select, sha(original.encode()), sha(expanded.encode())


def span_hash(doc, interval):
    """Hash only JSON token bytes; do not decode hidden scenario strings or actual init contents."""
    a,b=interval
    return sha(b'\0'.join(m.group() for m in TOKEN.finditer(doc.raw,a,b)))


def task_views(doc, root, ids):
    out={}
    for span in doc.array(root["tasks"]):
        f=doc.fields(span[0]); tid=doc.scalar(f["id"])
        if tid not in ids:
            continue
        u=doc.fields(f["user_scenario"][0])
        out[tid]={"initial_state":span_hash(doc,f["initial_state"]),
                  **{name:(span_hash(doc,u[name]) if name in u else None)
                     for name in ("persona","instructions","goal_shifts")}}
    return out


def source_data(doc,r):
    info=doc.fields(r["info"][0]);env=doc.fields(info["environment_info"][0])
    return {"policy":s.digest(doc.scalar(env["policy"])),"domain":doc.scalar(env["domain_name"]),
            "agent":doc.scalar(doc.fields(info["agent_info"][0])["llm"]),
            "user":doc.scalar(doc.fields(info["user_info"][0])["llm"]),
            "commit":doc.scalar(info["git_commit"])}


def material(doc, span, entry, task):
    fields=doc.fields(span[0]); msgs=s.public_messages(doc,fields["messages"])
    events,errs=s.visible(msgs)
    assert not errs
    vh=s.digest(events)
    if "visible_sha256" in entry:
        assert entry["visible_sha256"]==vh
    ident={**entry,"visible_sha256":vh}
    view,states,_=s.project(doc,span,ident,task)
    terms=s.receipts(msgs)
    return vh, dict(model=entry["agent"],features=s.coverage_features(events,view),
                    certs=s.certificate_features(events,states,terms))


def main():
    started=time.monotonic_ns()
    for k,h in read(HERE/"plan.lock.json").items():
        assert sha((EXP/k).read_bytes())==h
    for name,h in read(OLD/"support.lock.json")["files"].items():
        assert sha((OLD/name).read_bytes())==h
    roster=read(OLD/"roster.json")
    ts={r["task"]:r for r in roster["selected"]}
    locked=read(OLD/"selection.json")["tasks"]
    oldcost=read(OLD/"selection_costs.json")
    inventory=read(s.V15/"archive_inventory.json")["archives"]
    pins={r["path"]:r for r in read(s.V14/"source_manifest.json")["files"]}
    original=defaultdict(dict); mats=defaultdict(dict); manifest=defaultdict(dict)
    scenebind={};ids=defaultdict(set); episode_hashes=defaultdict(set)
    for t,r in ts.items():
        q=r["model_heldout_query"]
        ids[t].add(q["record_id"]);episode_hashes[t].add(q["visible_sha256"])
        for i,e in enumerate(r["model_heldout_pool"],1):
            original[e["file"]][e["position"]]=(t,f"S{i}",e)
    base_bytes=0
    for name,posmap in original.items():
        b=(s.CACHE/name).read_bytes();base_bytes+=len(b);assert sha(b)==pins[name]["sha256"]
        doc=s.Document(b);root=doc.fields(); views=task_views(doc,root,set(ts))
        for t in ts:
            assert scenebind.setdefault(t,views[t])==views[t]
        for pos,span in enumerate(doc.array(root["simulations"])):
            if pos not in posmap:continue
            t,role,e=posmap[pos];v,m=material(doc,span,e,t)
            mats[t][role]=m
            assert v not in episode_hashes[t] and e["record_id"] not in ids[t]
            ids[t].add(e["record_id"]);episode_hashes[t].add(v)
            manifest[t][role]={k:e[k] for k in ("file","record_id","position","agent","user_model","visible_sha256","trial","declared_seed")}
    select,initial_code,expanded_code=exact_selector()
    for t in ts:
        assert select(t,mats[t],roster["seed"])==locked[t]
    overall=Counter(); bytask={t:Counter() for t in ts}; archives=[]; candidates=[]
    refenv=next(iter(oldcost["runtime_objects"].values()))
    assert len(refenv)==7
    def stage(t,k):
        bytask[t][k]+=1;overall[k]+=1
    extra_bytes=0
    for row in sorted(inventory,key=lambda v:v["path"]):
        name=row["path"]; ar=dict(path=name,pinned_sha256=row["sha256"],bytes=row["bytes"])
        archives.append(ar)
        try:
            b=(s.CACHE/name).read_bytes();extra_bytes+=len(b)
            assert sha(b)==row["sha256"] and len(b)==row["bytes"]
            assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==row["git_blob"]
            doc=s.Document(b);root=doc.fields();src=source_data(doc,root);ar.update(src)
            assert src["domain"]=="airline" and src["agent"]==row["model"] and src["user"]==row["user_model"]
            assert src["policy"]==row["policy_sha256"] and src["commit"]==row["runtime_git_commit"]
            allowed={t for t,r in ts.items() if src["agent"]!=r["model_heldout_query"]["agent"]
                     and src["user"]!=r["model_heldout_query"]["user_model"]}
            if not allowed:
                ar["status"]="held_query_actor_or_user";continue
            env=s.runtime(s.CACHE,src["commit"])
            ar["environment_matches_all_seven"]=(env==refenv and len(env)==7 and all(env.values()))
            if not ar["environment_matches_all_seven"]:
                ar["status"]="environment_mismatch";continue
            views=task_views(doc,root,allowed)
            eligible={t for t in allowed if t in views and views[t]==scenebind[t] and src["policy"]==ts[t]["policy_sha256"]}
            ar["scenes_and_policy_pass"]=sorted(eligible);ar["eligible_actor_and_user"]=sorted(allowed)
            ar["status"]="checked"
            for pos,span in enumerate(doc.array(root["simulations"])):
                f=doc.fields(span[0]);t=doc.scalar(f["task_id"])
                if t not in allowed:continue
                stage(t,"same_task_distinct_source_actor_and_user")
                if t not in eligible:stage(t,"scene_or_policy_unverified");continue
                if doc.scalar(f["termination_reason"])!="user_stop":stage(t,"not_native_user_stop");continue
                stage(t,"scene_policy_environment_terminal")
                rid=doc.scalar(f["id"])
                ticket=dict(file=name,position=pos,record_id=rid,agent=src["agent"],user_model=src["user"],
                            trial=doc.scalar(f["trial"]),declared_seed=doc.scalar(f["seed"]),runtime_commit=src["commit"])
                rowout={"task":t,**ticket};candidates.append(rowout)
                if (name,pos) in [(e["file"],e["position"]) for e in [*ts[t]["model_heldout_pool"],ts[t]["model_heldout_query"]]]:
                    stage(t,"registered_coordinate");rowout["status"]="registered_coordinate";continue
                if rid in ids[t]:stage(t,"duplicate_record_id");rowout["status"]="duplicate_record_id";continue
                stage(t,"additional_support_projections_read")
                try:
                    vh,m=material(doc,span,ticket,t)
                except (KeyError,ValueError,TypeError,AssertionError) as err:
                    stage(t,"invalid_visible_projection");rowout.update(status="invalid_visible_projection",error=str(err));continue
                rowout["visible_sha256"]=vh
                if vh in episode_hashes[t]:
                    stage(t,"duplicate_visible");rowout["status"]="duplicate_visible";continue
                ids[t].add(rid);episode_hashes[t].add(vh)
                slot=f"S{len(mats[t])+1}";mats[t][slot]=m
                rowout.update(slot=slot,status="included");manifest[t][slot]={**ticket,"visible_sha256":vh}
                stage(t,"included")
        except (KeyError,FileNotFoundError,ValueError,AssertionError) as err:
            ar.update(status="unverified_missing_or_invalid_source",error=repr(err))
    outcomes={};tselect=time.perf_counter_ns()
    for t in ts:
        w=select(t,mats[t],roster["seed"])
        outcomes[t]={"original":{k:locked[t][k] for k in ("coverage","evidence","random","changed")},
                     "expanded":w,"original_roles":3,"expanded_roles":len(mats[t]),"roles":manifest[t],
                     "same_task_counts":dict(bytask[t]),"scene_raw_token_hashes":scenebind[t],
                     "query_source_models_omitted":[ts[t]["model_heldout_query"][k] for k in ("agent","user_model")]}
    elapsed_select=time.perf_counter_ns()-tselect
    def best(x):
        return max(p["evidence_rank"] for p in x["options"])
    summary=dict(tasks=len(ts),original_total_roles=sum(len(r["model_heldout_pool"]) for r in ts.values()),
                 extra_total_roles=overall["included"],expanded_total_roles=sum(len(m) for m in mats.values()),
                 original_pairs=sum(len(v["options"]) for v in locked.values()),
                 expanded_pairs=sum(len(v["expanded"]["options"]) for v in outcomes.values()),
                 more_roles=sum(x["expanded_roles"]>3 for x in outcomes.values()),
                 expanded_coverage_changes=sum(x["original"]["coverage"]!=x["expanded"]["coverage"] for x in outcomes.values()),
                 expanded_evidence_changes=sum(x["original"]["evidence"]!=x["expanded"]["evidence"] for x in outcomes.values()),
                 after_evidence_differs_from_coverage=sum(x["expanded"]["changed"] for x in outcomes.values()),
                 originally_witnessed=sum(best(x)>[0,0] for x in locked.values()),
                 newly_witnessed=sum(best(locked[t])==[0,0] and best(x["expanded"])>[0,0] for t,x in outcomes.items()),
                 improved_best_evidence_rank=sum(best(x["expanded"])>best(locked[t]) for t,x in outcomes.items()))
    output=dict(summary=summary,counts=dict(overall),programs={"registered_selector_sha256":initial_code,"same_model_filter_selector_sha256":expanded_code},
                archives=archives,candidates=candidates,tasks=outcomes,seven_pinned_runtime_objects=refenv,
                limits="Initial task metadata, immutable environment Git objects and model isolation are certified; live restoration, independent stochastic trials, unseen families or better evaluation performance are not established.")
    if "--verify" in sys.argv:
        assert read(HERE/"comparison.json") == output
        already = read(HERE/"costs.json")
        assert already["decoded_extra_supports"] == overall["additional_support_projections_read"]
        assert already["original_archive_bytes"] == base_bytes and already["extra_archive_bytes"] == extra_bytes
        print("Exact replay of nine tasks, six archive bindings, all witnesses and role hashes.")
        return
    write("comparison.json",output)
    write("costs.json",dict(original_archive_bytes=base_bytes,extra_archive_bytes=extra_bytes,
                            on_wire_bytes=0,selection_ms=elapsed_select/1e6,total_ms=(time.monotonic_ns()-started)/1e6,
                            decoded_original_supports=27,decoded_extra_supports=overall["additional_support_projections_read"],
                            decoded_query_records=0,decoded_grading_fields=0,borrowed_extra_score_labels=0,model_calls=0))
    print(summary,dict(overall));print([(t,x["expanded_roles"],x["expanded"]["changed"]) for t,x in outcomes.items()])


if __name__=="__main__":
    main()
