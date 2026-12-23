"""Role-separated projection of allowlisted new IDs. Reserve ID content never deserialized."""
from collections import Counter
import importlib.util
from pathlib import Path
import sys

from freeze_queue import HERE, EXP, REPO, load, sha, tag, write, EXPOSURE, FAMILIES, FORMAL, PRIOR
ORIGIN=EXP/'formal_v1/tool/materials'
spec=importlib.util.spec_from_file_location('formal_project',ORIGIN/'prepare.py')
project=importlib.util.module_from_spec(spec);spec.loader.exec_module(project)
hist=project.previous
V1=project.v1
def pathreceipt(x,data):
    write(HERE/x,data)
    return {'path':x,'sha256':sha(HERE/x),'bytes':(HERE/x).stat().st_size}
def build():
    design=load(HERE/'queue.lock.json')
    for p,h in design['sources'].items():assert sha(REPO/p)==h
    original=load(EXPOSURE)
    old=set(original['original_tool_task_ids_with_prior_development_exposure'])|set(original['original_tool_task_ids_consumed_for_this_frozen_comparison'])
    selected={t['source_task']for t in design['development']}
    unopened={t['source_task']for t in design['held_out_metadata_only']}
    assert len(old)==101 and len(unopened)==38 and not unopened&(old|selected)
    archives={Path(r['path']).name:r for r in load(project.SOURCE)}
    scenarios,oldfps,oldroles,groups,sizes=hist.all_runs(hist.DEFAULT,old,selected,archives)
    prior_scs=set.union(*scenarios.values()); prior_native={r['native_sha256']for r in oldroles}
    # Field slicing in allowed_records examines only a task number for non-allowlisted records.
    old_neutral=set()
    for name in archives:
        dom=name.removesuffix('.json').rsplit('-',1)[1]
        nums={int(t.rsplit('-',1)[1]) for t in old if t.split('-')[1]==dom}
        for _,r,_ in project.allowed_records((hist.DEFAULT/name).read_bytes(),nums):
            old_neutral.add(project.neutral(V1.without_origin_fields(r['traj'])))
    family={r['task_id']:r['family_id']for r in load(FAMILIES)['tasks']}
    ep=load(project.ORIGIN_ENDPOINTS)['endpoints']
    seen=set();seen_native=set();seen_scs=set();seen_neutral=set();files={};roster=[];sourcegrid=[];audit=[]
    for rank,entry in enumerate(design['development'],1):
        task=entry['source_task'];bid='t-'+tag('blind-task',task)[:18];g=groups[task];allr=[a for rs in g.values()for a in rs]
        sc={a['meta']['scenario_sha256'] for a in allr}
        summary=dict(source_task=task,task_alias=bid,rank=rank,domain=entry['domain'],family=family[task],all_native_records=len(allr),complete_native_records=sum(r['complete']for r in allr),source_termination_reasons=dict(Counter(r['reason']for r in allr)))
        roles,available,err=hist.roles_for(task,g,oldfps,seen)
        summary['available_by_model']=available
        if len(sc)!=1 or sc&(prior_scs|seen_scs):err='missing_or_conflicting_or_previously_used_scenario_identity'
        seen_scs.update(sc)
        if err:
            summary.update(accepted=False,reason=err);audit.append(summary);continue
        trials={role:{r['trial']for _,rr,r in roles if rr==role}for role in ('query','support')}
        assert not trials['query']&trials['support']
        models={role:dict(Counter(m for m,rr,r in roles if rr==role))for role in ('query','support')}
        assert sorted(models['query'].values())==[1,1] and len(models['support'])==2 and sum(models['support'].values())==8
        seen_here=set();native_here=set();neut_here=set();s_pool=[];queries=[];src=[];counts=Counter();policy=None;errs=[]
        for model,role,r in roles:
            rec=r['record'];fp,flags=project.trace_checks(rec)
            completeidreuse=not flags.pop('no_completed_call_id_reuse')
            if not all(flags.values()) or fp!=r['signature']:errs.append('invalid_raw_call_receipt_linkage')
            raw=V1.without_origin_fields(rec['traj']);neutral=project.neutral(raw);native=r['meta']['native_sha256']
            if fp in (oldfps|seen|seen_here) or native in (prior_native|seen_native|native_here) or neutral in (old_neutral|seen_neutral|neut_here):errs.append('duplicate_source_or_visible_transcript')
            seen_here.add(fp);native_here.add(native);neut_here.add(neutral)
            p=V1.policy_lines(rec['traj'][0]['content'].strip())
            if policy is not None and p!=policy:errs.append('policy_mismatch')
            policy=p
            curr=s_pool if role=='support' else queries
            ordinal=len(curr)+1;alias=f'S{ordinal:02}' if role=='support' else 'current'
            tr,stats=project.project(alias,raw,task);counts.update(stats);curr.append(tr)
            src.append({'task_alias':bid,'role':role,'ordinal':ordinal,'archive':r['meta']['file'],'archive_sha256':archives[r['meta']['file']]['sha256'],'native_index':r['index'],'model':model,'trial':r['trial'],'source_record_sha256':native,'visible_source_sha256':fp,'neutral_visible_sha256':neutral,'projected_trace_sha256':V1.sha(tr),'source_scenario_opaque_sha256':r['meta']['scenario_sha256'],'repeat_completed_call_id':completeidreuse,'projected_policy_sha256':V1.sha(policy)})
        if errs:
            summary.update(accepted=False,reason=sorted(set(errs)));audit.append(summary);continue
        seen.update(seen_here);seen_native.update(native_here);seen_neutral.update(neut_here)
        assert len(queries)==2 and len(s_pool)==8
        opening=next(e for e in s_pool[0]['events']if e['role']=='user' and e.get('text'))
        gen={'task_id':bid,'objective':opening['text'],'policy':policy,'endpoints':ep,'support_pool':s_pool}
        gfile=pathreceipt('generation/'+bid+'.json',gen)
        rlist=[]
        for n,q in enumerate(queries,1):
            qid='q-'+tag('blind-query',task,n)[:18]
            f=pathreceipt('reference/'+qid+'.json',{'policy':policy,'endpoints':ep,'query':q})
            rlist.append({'ordinal':n,'blind_query_alias':qid,**f})
        roster.append({**entry,'rank':rank,'task_alias':bid,'source_scenario_opaque_sha256':next(iter(sc)),'generation':gfile,'reference':rlist,'generation_objective_source':{'support':'S01','event':opening['id']},'source_model_counts':models})
        sourcegrid+=src;summary.update(accepted=True,reason=None,role_trials={k:sorted(v)for k,v in trials.items()},role_model_counts=models,event_counts=dict(counts));audit.append(summary)
    for r in roster:
        for f in [r['generation'],*r['reference']]:files[f['path']]=f['sha256']
    write(HERE/'role_index.json',{'tasks':roster,'omitted_tasks':[r for r in audit if not r['accepted']]})
    write(HERE/'source_roles.json',{'rows':sourcegrid})
    write(HERE/'audit.json',{'planned_tasks':12,'accepted_tasks':len(roster),'source_reserve_ids':len(unopened),'reserve_ids_decoded':0,'prior_task_ids_compared':len(old),'prior_raw_records_compared':len(oldroles),'prior_scenario_identities':len(prior_scs),'prior_visible_identities':len(oldfps),'prior_reasoning_scrubbed_identities':len(old_neutral),'prior_prediction_overlap_task_ids':0,'eligible_source_models':V1.MODELS,'globally_distinct_new_raw_visible_and_reasoning_scrubbed_transcripts':[len(seen_native),len(seen),len(seen_neutral)],'source_archives':archives,'rows':audit,'network_bytes':0,'model_calls_during_construction':0,'scope':'Original fixed-source media shared across tasks. The four source objects were byte-hashed in full. Only selected and known historical IDs were decoded; no reserve task payload or source reward was parsed. Development shares known families with old studies, not with the remaining reserve. Privacy is deterministic masking of visible structured identities and reasoning; the historical text is not a guarantee against every possible free-text identifier.'})
    for s in ['queue.lock.json','reference_protocol.lock.json','build_packets.py','role_index.json','source_roles.json','audit.json']:files[s]=sha(HERE/s)
    dependencies=[ORIGIN/'prepare.py',EXP/'scale_v3_dev/next_cohort/prepare.py',EXP/'scale_v3_dev/next_cohort/freeze.py',EXP/'scale_v1/tool/build_sample.py',EXP/'scale_v2_dev/materials/build_materials.py',EXP/'scale_v2_dev/admission/tool/call_linkage_diagnostic_v2.py',EXP/'scale_v2_dev/admission/tool/audit.py',REPO/'scripts/import_tau.py',project.SOURCE,project.ORIGIN_ENDPOINTS]
    write(HERE/'materials.lock.json',{'stage':'prospective-known-family-role-packets','files':files,'sources':{str(p.relative_to(REPO)):sha(p) for p in dependencies}})
    print('accepted',len(roster),'of',len(audit),'support',len(seen)-2*len(roster),'queries',2*len(roster),'failed',[(r['source_task'],r['reason'])for r in audit if not r['accepted']],'sha',sha(HERE/'materials.lock.json'),flush=True)
if __name__=='__main__':build()
