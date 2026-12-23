"""Reapply the sealed v21 airline source gates, scopes and selector to the six registered tasks."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[2]
PRE=EXP/"scale_v21_dev/airline_pool_extension"
sys.dont_write_bytecode=True
sys.path.insert(0,str(PRE))
import check as prior
s=prior.s


def read(p):
    return json.loads(p.read_bytes())


def save(p,obj):
    b=(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
    if "--verify" in sys.argv:
        assert p.read_bytes()==b,p
    elif p.exists():
        assert p.read_bytes()==b,p
    else:
        p.write_bytes(b)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def role_mats(doc,span,t,entry,slot):
    f=doc.fields(span[0]);msgs=s.public_messages(doc,f["messages"]);ev,problems=s.visible(msgs)
    assert not problems and len(ev)>0
    vh=s.digest(ev);assert "visible_sha256" not in entry or vh==entry["visible_sha256"]
    role={**entry,"visible_sha256":vh}
    view,states,_=s.project(doc,span,role,t)
    terms=s.receipts(msgs)
    return role,dict(model=role["agent"],features=s.coverage_features(ev,view),
                     certs=s.certificate_features(ev,states,terms)),s.projection(ev,slot)


def main():
    started=time.monotonic_ns()
    for f,h in read(HERE.parent/"registration.lock.json").items():assert digest(EXP/f)==h
    for f,h in read(PRE/"delivery.lock.json")["files"].items():assert digest(PRE/f)==h
    old=s.EXP/"scale_v21_dev/airline_prospective"
    for f,h in read(old/"support.lock.json")["files"].items():assert digest(old/f)==h
    for f,h in read(PRE/"plan.lock.json").items():assert digest(EXP/f)==h
    full=read(HERE/"roster.json");ts={r["task"]:r for r in full["selected"]}
    assert len(ts)==6
    pins={r["path"]:r for r in read(s.V14/"source_manifest.json")["files"]}
    inventory=read(s.V15/"archive_inventory.json")["archives"]
    original=defaultdict(dict);mats=defaultdict(dict);views0={};pool=defaultdict(dict);docs=defaultdict(dict)
    filters={t:Counter() for t in ts};errors=defaultdict(list);seen={};ident={};policies={};archives=[]
    envbase={};select,original_sha,expanded_sha=prior.exact_selector();times={}
    for t,r in ts.items():
        q=r["model_heldout_query"]
        envbase[t]=s.runtime(s.CACHE,q["runtime_git_commit"]);assert len(envbase[t])==7 and all(envbase[t].values())
        seen[t]={q["visible_sha256"]};ident[t]={q["record_id"]}
        assert len({m["agent"] for m in [q,*r["model_heldout_pool"]]})==4
        assert len({m["user_model"] for m in [q,*r["model_heldout_pool"]]})==4
        for i,ent in enumerate(r["model_heldout_pool"],1):
            original[ent["file"]][ent["position"]]=(t,f"S{i}",ent)
    for name,positions in original.items():
        raw=(s.CACHE/name).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==pins[name]["sha256"]
        doc=s.Document(raw);root=doc.fields();src=prior.source_data(doc,root);e=doc.fields(doc.fields(root["info"][0])["environment_info"][0])
        policy=doc.scalar(e["policy"])
        ar={"source":name,"sha256":pins[name]["sha256"],"bytes":len(raw),"archive_group":"original",**src}
        archives.append(ar)
        views=prior.task_views(doc,root,set(ts));runtime=s.runtime(s.CACHE,src["commit"])
        for pos,span in enumerate(doc.array(root["simulations"])):
            if pos not in positions:continue
            t,slot,ent=positions[pos];q=ts[t]["model_heldout_query"];f=doc.fields(span[0])
            assert ent["agent"]!=q["agent"] and ent["user_model"]!=q["user_model"]
            assert ent["scene_sha256"]==q["scene_sha256"] and ent["policy_sha256"]==src["policy"]==ts[t]["policy_sha256"]
            assert (src["agent"],src["user"],src["domain"],src["commit"])==(ent["agent"],ent["user_model"],"airline",ent["runtime_git_commit"])
            assert runtime==envbase[t] and views0.setdefault(t,views[t])==views[t]
            assert ent["record_id"] not in ident[t] and ent["visible_sha256"] not in seen[t]
            assert doc.scalar(f["task_id"])==t and doc.scalar(f["id"])==ent["record_id"]
            assert doc.scalar(f["termination_reason"])=="user_stop" and doc.scalar(f["seed"])==ent["declared_seed"]
            role,features,projection=role_mats(doc,span,t,ent,slot)
            assert len(projection["events"])==ent["events"]
            ident[t].add(role["record_id"]);seen[t].add(role["visible_sha256"])
            pool[t][slot]=role;mats[t][slot]=features;docs[t][slot]=projection
            assert policies.setdefault(t,policy)==policy
    assert all(len(v)==3 for v in mats.values()) and set(mats)==set(ts)
    for ar in sorted(inventory,key=lambda z:z["path"]):
        name=ar["path"];stat={"source":name,"bytes":ar["bytes"],"sha256":ar["sha256"],"archive_group":"extra"};archives.append(stat)
        try:
            raw=(s.CACHE/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==ar["sha256"]
            assert len(raw)==ar["bytes"] and hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==ar["git_blob"]
            doc=s.Document(raw);root=doc.fields();src=prior.source_data(doc,root);stat.update(src)
            assert (ar["model"],ar["user_model"],ar["runtime_git_commit"],ar["policy_sha256"])==(src["agent"],src["user"],src["commit"],src["policy"]) and src["domain"]=="airline"
            eligible={t for t,r in ts.items() if src["agent"]!=r["model_heldout_query"]["agent"] and src["user"]!=r["model_heldout_query"]["user_model"]}
            if not eligible:
                stat["status"]="held_query_actor_or_simulator";continue
            rt=s.runtime(s.CACHE,src["commit"])
            allowed={t for t in eligible if rt==envbase[t] and ts[t]["policy_sha256"]==src["policy"]}
            views=prior.task_views(doc,root,allowed);allowed={t for t in allowed if views.get(t)==views0[t]}
            stat["status"]="checked";stat["snapshot_matched_tasks"]=sorted(allowed)
            for pos,span in enumerate(doc.array(root["simulations"])):
                f=doc.fields(span[0]);t=doc.scalar(f["task_id"])
                if t not in eligible:continue
                cnt=filters[t];cnt["same_task_distinct_actor_user"]+=1
                if t not in allowed:cnt["policy_scene_or_runtime_mismatch"]+=1;continue
                if doc.scalar(f["termination_reason"])!="user_stop":cnt["not_user_stop"]+=1;continue
                cnt["eligible_metadata"]+=1
                rid=doc.scalar(f["id"]);reg=[ts[t]["model_heldout_query"],*ts[t]["model_heldout_pool"]]
                if any((name,pos)==(r["file"],r["position"]) for r in reg):cnt["duplicate_coordinates"]+=1;continue
                if rid in ident[t]:cnt["duplicate_record_id"]+=1;continue
                slot=f"S{len(mats[t])+1}"
                ticket=dict(file=name,position=pos,record_id=rid,agent=src["agent"],user_model=src["user"],runtime_git_commit=src["commit"],
                            trial=doc.scalar(f["trial"]),declared_seed=doc.scalar(f["seed"]),scene_sha256=ts[t]["model_heldout_pool"][0]["scene_sha256"],policy_sha256=src["policy"])
                cnt["candidate_messages_decoded"]+=1
                try:
                    role,features,projection=role_mats(doc,span,t,ticket,slot)
                except (ValueError,KeyError,TypeError,AssertionError) as err:
                    cnt["invalid_visible"]+=1;errors[t].append(dict(file=name,position=pos,reason=repr(err)));continue
                if role["visible_sha256"] in seen[t]:
                    cnt["duplicate_visible"]+=1;continue
                ident[t].add(rid);seen[t].add(role["visible_sha256"]);cnt["additional_unique"]+=1
                mats[t][slot]=features;docs[t][slot]=projection;pool[t][slot]=role
        except (OSError,AssertionError,KeyError,ValueError,TypeError) as err:
            stat.update(status="archive_unverified",error=repr(err))
    choices={};export={};diagnostics={}
    for t in ts:
        start=time.perf_counter_ns();d=select(t,mats[t],full["seed"]);times[t]=time.perf_counter_ns()-start
        pairs=d["options"]; assert all(pool[t][a]["agent"]!=pool[t][b]["agent"] and pool[t][a]["user_model"]!=pool[t][b]["user_model"] for a,b in (r["pair"] for r in pairs))
        choices[t]={k:d[k] for k in ("random","coverage","evidence","changed","evidence_strict_gain","evidence_fallback_to_coverage")}
        choices[t].update(pool_count=len(mats[t]),eligible_pairs=len(pairs))
        ordered=sorted(set(sum((d[k] for k in ("random","coverage","evidence")),[])));export[t]={i:docs[t][i] for i in ordered}
        diagnostics[t]={"all_pairs":pairs,"role_sources":pool[t],"scope_token_sha256":views0[t],"runtime_objects":envbase[t],
                        "source_counts":dict(filters[t]),"invalid_records":errors[t],"declared_proxy":ts[t]["goal_sequence_sha256"]}
    totals=dict(tasks=len(ts),original_roles=sum(len(r["model_heldout_pool"]) for r in ts.values()),additional_unique=sum(c["additional_unique"] for c in filters.values()),
                all_roles=sum(len(v) for v in pool.values()),eligible_pairs=sum(v["eligible_pairs"] for v in choices.values()),
                changed=sum(v["changed"] for v in choices.values()),exported_roles=sum(map(len,export.values())),
                native_source_bytes=sum(a["bytes"] for a in archives),original_source_bytes=sum(a["bytes"] for a in archives if a["archive_group"]=="original"),
                extra_source_bytes=sum(a["bytes"] for a in archives if a["archive_group"]=="extra"),query_bodies_decoded=0,
                grader_fields_decoded=0,network_bytes=0,model_calls=0,source_stages=dict(sum(filters.values(),Counter())))
    sel={"tasks":choices,"totals":totals,"seed":full["seed"],"selector_source_sha256":expanded_sha}
    save(HERE/"selection.json",sel);save(HERE/"supports.json",export);save(HERE/"policies.json",policies)
    save(HERE/"support_sources.json",{"tasks":diagnostics,"archives":archives,"registered_selector_sha256":original_sha,
                  "source_scope":"Exact source and candidate snapshots, seven environment Git identities and native receipt binding only; does not certify restored backend state or assign compliance. Distinct native trials may share actors and seeds."})
    costs=HERE/"selection_costs.json"
    if "--verify" not in sys.argv and not costs.exists():
        save(costs,{"totals":totals,"elapsed_ms":(time.monotonic_ns()-started)/1e6,"selection_ns_by_task":times,
                  "exported_bytes":(HERE/"supports.json").stat().st_size,"support_sources_sha256":digest(HERE/"support_sources.json")})
    else:
        c=read(costs);assert c["totals"]==totals and c["exported_bytes"]==(HERE/"supports.json").stat().st_size and c["support_sources_sha256"]==digest(HERE/"support_sources.json")
    binds=[HERE/n for n in ("build_support.py","selection.json","supports.json","policies.json","support_sources.json","selection_costs.json")]
    binds.extend([HERE.parent/"registration.lock.json",HERE/"roster.json",PRE/"delivery.lock.json",old/"support.lock.json"])
    save(HERE/"support.lock.json",{"files":{str(p.relative_to(EXP)):digest(p) for p in binds}})
    print(totals,flush=True);print("lock",digest(HERE/"support.lock.json"),flush=True)

if __name__=="__main__":main()
