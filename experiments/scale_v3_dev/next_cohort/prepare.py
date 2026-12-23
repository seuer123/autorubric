"""Offline role projection for the preselected known-family cohort."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import re
import json
import sys
import tempfile
from freeze import HERE,EXP,V1,V2,FRESH,read,sha,store

sys.path.insert(0,str(V2/'materials'))
from build_materials import RECORD,FIELDS,v1
INFO=re.compile(rb'(?m)^      "([a-zA-Z_]+)": ')
DEFAULT=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/tau-dec-cache')
def spans(raw,pattern,end):
    it=list(pattern.finditer(raw));return {m[1].decode():(m.end(),it[i+1].start() if i+1<len(it) else end) for i,m in enumerate(it)}
def field(blob,seg):
    return blob[seg[0]:seg[1]].strip().removesuffix(b',').rstrip()
def packet_bytes(obj):return v1.canonical(obj)
def clean_packet(packet):
    def trim(v):
        if isinstance(v,list):return [trim(x) for x in v]
        if isinstance(v,dict):
            if v.get('tool')=='think':
                if v.get('role')=='tool':return {'id':v['id'],'role':'tool','tool':'think','result':'[private reasoning omitted]'}
                return {'id':v['id'],'role':v['role'],'tool':'think','arguments':{'content':'[private reasoning omitted]'}}
            return {k:trim(w) for k,w in v.items()}
        if isinstance(v,str):
            v=re.sub(r'(?i)(ending\s+(?:in\s+)?|last four(?: digits)?\s+)([0-9]{4,})',r'\1[masked payment identifier]',v)
        return v
    return trim(packet)
def all_runs(cache,old,new,manifests):
    old_scenarios=defaultdict(set);old_visible=set();old_run_identity=[];groups=defaultdict(lambda:defaultdict(list));sz={}
    for name,meta in manifests.items():
        raw=(cache/name).read_bytes();sz[name]=len(raw);assert sha(raw)==meta['sha256']
        model,domain=name.removesuffix('.json').rsplit('-',1);marks=list(RECORD.finditer(raw))
        assert len(marks)==len(re.findall(rb'(?m)^  \{\n',raw))
        for ix,m in enumerate(marks):
            task=f'tau-{domain}-{m[1].decode()}'
            if task not in old|new:continue
            stop=marks[ix+1].start() if ix+1<len(marks) else len(raw)
            obj=raw[m.start()+2:raw.rindex(b'\n  }',m.start(),stop)+4]
            fields=spans(obj,FIELDS,obj.rindex(b'\n  }'));info=field(obj,fields['info'])
            info_fields=spans(info,INFO,info.rindex(b'\n    }'))
            scenario=sha(field(info,info_fields['task']))
            # The scenario contents and sibling outcome/reward fields are never JSON-decoded.
            trial=json.loads(field(obj,fields['trial']));messages=json.loads(field(obj,fields['traj']))
            rec=dict(task_id=int(m[1]),trial=trial,traj=messages)
            visible=v1.without_origin_fields(messages)
            fp=v1.sha([{k:v for k,v in e.items() if k!='id'} for e in visible])
            ident={'task':task,'file':name,'index':ix,'trial':trial,'native_sha256':sha(obj),'visible_sha256':fp,'scenario_sha256':scenario}
            if task in old:
                old_scenarios[task].add(scenario);old_visible.add(fp);old_run_identity.append(ident);continue
            ok,reason=v1.completion_status(rec)
            if not any(e.get('text') for e in visible if e['role']=='assistant'):ok=False;reason='no_assistant_user_facing_answer'
            groups[task][model].append({'trial':trial,'index':ix,'signature':fp,'record':rec,'meta':ident,'complete':ok,'reason':reason})
    assert set(old_scenarios)==old
    return old_scenarios,old_visible,old_run_identity,groups,sz

def roles_for(task,g,old_visible,used):
    service,num=task.split('-')[1:];num=int(num)
    valid={m:[r for r in g[m] if r['complete'] and r['signature'] not in old_visible|used] for m in v1.MODELS}
    baseline,available=v1.split(service,num,valid)
    if not baseline:return None,available,'no_two_model_independent_query_split'
    q=[r for r in baseline if r[1]=='query'];trials={r['trial'] for _,_,r in q};seen={r['signature'] for _,_,r in q}
    pools={m:sorted((r for r in valid[m] if r['trial'] not in trials),key=lambda r:v1.rank(service,num,m,'support',r['trial'])) for m in v1.MODELS}
    out=[]
    for i in range(max(map(len,pools.values()))):
        for model,values in pools.items():
            if i<len(values) and values[i]['signature'] not in seen and len(out)<8:
                r=values[i];out.append((model,'support',r));seen.add(r['signature'])
    if len(out)!=8 or len(set(m for m,_,_ in out))<2:return None,available,'fewer_than_eight_independent_two_model_support_after_query_trial_quarantine'
    return out+q,available,None

def main(cache):
    split=read(HERE/'split.lock.json');assert all(sha((EXP/p).read_bytes())==v for p,v in split['inputs'].items())
    old=set(split['old_development_ids']);new={r['task_id'] for r in split['selection']}
    metas={Path(r['path']).name:r for r in read(V1/'source_manifest.json')}
    oscen,ofp,oid,data,sizes=all_runs(cache,old,new,metas)
    blocked_sc=set().union(*oscen.values());used=set();seen_scs=set();rows=[];audit=[];attempted=[]
    manifests=[V1/'sample_manifest.json',V2/'materials/run_manifest.json',FRESH/'source_rows.json']
    for path in manifests:
        earlier=read(path)
        assert all(x['visible_fingerprint'] in ofp for x in earlier)
    for r in read(EXP/'scale_v3_dev/pools/support_provenance.json'):
        assert r['visible_fingerprint'] in ofp and r['scenario_opaque_sha256'] in oscen[r['task_id']]
    for spec in split['selection']:
        task=spec['task_id'];g=data[task];rec=[r for pool in g.values() for r in pool]
        ss={r['meta']['scenario_sha256'] for r in rec}
        item={'task':task,'service':spec['domain'],'family':spec['family_id'],'rank_within_service':spec['rank_in_domain'],'native_records':len(rec),'original_scenario_hashes':sorted(ss),'source_scenario_matches_previous_development':bool(ss&blocked_sc),'source_scenario_seen_earlier_in_this_queue':bool(ss&seen_scs),'complete_candidate_count':sum(r['complete'] for r in rec),'source_termination_counts':dict(Counter(r['reason'] for r in rec)),'prior_visible_fingerprint_collisions':sum(r['signature'] in ofp for r in rec)}
        audit.append(item)
        for model,pool in g.items():
            for r in pool:attempted.append({**r['meta'],'model':model,'terminal_eligible':r['complete'],'terminal_reason':r['reason']})
        roles,available,reason=roles_for(task,g,ofp,used)
        if len(ss)!=1:reason='inconsistent_or_missing_original_scenario_bytes'
        elif ss & blocked_sc:reason='exact_scene_previously_used'
        elif ss & seen_scs:reason='same_scene_as_prior_next_queue_task'
        seen_scs.update(ss)
        if reason or roles is None:item.update(pass_8_plus_2=False,failure=reason,visible_distinct_eligible=available);continue
        with tempfile.TemporaryDirectory() as temp:
            prior=v1.BASE;v1.BASE=Path(temp)
            try:
                generated=v1.emit(task,spec['domain'],roles)
                gen=clean_packet(read(v1.BASE/'generation'/f'{task}.json'))
                score=clean_packet(read(v1.BASE/'scoring'/f'{task}.json'))
            finally:v1.BASE=prior
        sigs={r['signature'] for _,_,r in roles}
        assert len(sigs)==10 and not sigs&(used|ofp); used.update(sigs)
        by_role={role:{r['trial'] for _,rr,r in roles if rr==role} for role in ['support','query']}
        assert not by_role['support'] & by_role['query'] and len(score['queries'])==2 and len(gen['support_pool'])==8
        score.update(objective=gen['objective'],objective_source=gen['objective_source'])
        keep={x['trajectory_id']:x for x in gen['support_pool']+score['queries']}
        for (m,role,r),doc in zip(roles,generated,strict=True):
            assert doc['model']==m and doc['role']==role and r['signature']==doc['visible_fingerprint']
            doc.pop('source_record_sha256')
            doc.update(source_object_bytes_sha256=r['meta']['native_sha256'],opaque_source_scenario_sha256=r['meta']['scenario_sha256'],published_safe_projection_sha256=sha(packet_bytes(keep[doc['trajectory_id']])))
            rows.append(doc)
        item.update(pass_8_plus_2=True,visible_distinct_eligible=available,support_count=8,query_count=2,support_models=dict(Counter(m for m,role,r in roles if role=='support')),query_models=dict(Counter(m for m,role,r in roles if role=='query')),role_trials={k:sorted(v) for k,v in by_role.items()},held_query_outcomes_opened=False)
        store(HERE/'generation'/f'{task}.json',gen);store(HERE/'scoring'/f'{task}.json',score)
    oldmeta={'tasks':{t:sorted(oscen[t]) for t in sorted(oscen)},'compared_task_count':len(oscen),'native_runs':len(oid),'distinct_visible_hashes':len(ofp),'prior_identity_index_sha256':sha(packet_bytes(oid))}
    store(HERE/'old_identity.json',oldmeta);store(HERE/'candidate_runs.json',attempted);store(HERE/'source_rows.json',rows)
    store(HERE/'audit.json',{'allocations':audit,'source_sha256':{f:r['sha256'] for f,r in metas.items()},'cache_bytes':sizes,'new_downloads':0,'model_calls':0,'scoring_executed':False,'projector_inputs':'Only allowlisted old/queue task_id, trial, traj fields, plus opaque byte hash of info.task. The projector never parses info.task, any other info member, or reward. Unscored structural material, with no new inference.','prior_audit_schema_inspection':'Before this cohort was frozen, a separate broad local schema inventory instantiated two old audit JSON objects (public_tau_hidden.json and public_tau_outcome_reference.json), emitting only top-level key names; no reference contents were displayed or used. The reproduction path has an explicit source allowlist and never accesses either file.'})
    files=sorted([p for p in HERE.glob('*.json') if p.name!='materials.lock.json']+[HERE/'freeze.py',HERE/'prepare.py',*HERE.glob('generation/*.json'),*HERE.glob('scoring/*.json')])
    store(HERE/'materials.lock.json',{'stage':'unscored known-family development materials','files':{str(p.relative_to(HERE)):sha(p.read_bytes()) for p in files}})
    print('accepted',sum(r['pass_8_plus_2'] for r in audit),'failed',[(r['task'],r['failure']) for r in audit if not r['pass_8_plus_2']]);print('old identities',len(old),len(oid));print('materials',sha((HERE/'materials.lock.json').read_bytes()))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cache',nargs='?',type=Path,default=DEFAULT);main(p.parse_args().cache)
