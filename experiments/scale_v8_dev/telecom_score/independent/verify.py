"""Independent replay from actual packets, predictions, solver receipts and final reference locks."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib
import json
import re
import sys
HERE=Path(__file__).resolve().parent
NEW=HERE.parent; EXP=NEW.parents[1];REPO=EXP.parent
V7=EXP/'scale_v7_dev';OLD=V7/'telecom_validation';SRC=V7/'telecom_pilot';FIX=SRC/'identity_projection_v2';REF=NEW.parent/'telecom_identity/reference_study'
ARMS=('random','coverage','same_pair_direct','candidate','scope_only')
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(f,x):
    b=(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode();p=HERE/f
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
def checklock(p,root):
    tab=read(p)['files'];assert all(sha(root/n)==h for n,h in tab.items()),p
    return sha(p)
def pk(r):return r['task'],r['query'],r['arm']
def cell(r):return (r['task'],r['query'],r['endpoint'])
def pos(r):return (*cell(r),r['arm'])
def ix(rr,key):
    gg={key(r):r for r in rr};assert len(gg)==len(rr);return gg
def reproject_text(a,b):
    pieces=re.split(r'(\[person-[0-9a-f]{8}\])',a)
    pat=''.join('(?:'+re.escape(v)+r'|\[customer-name-[0-9a-f]{10}\])' if i%2 else re.escape(v) for i,v in enumerate(pieces))
    return re.fullmatch(pat,b,re.S) is not None
def identity_fields(old,new):
    assert set(old)==set(new)
    diffs={k for k in old if old[k]!=new[k]};assert diffs<= {'text','result'}
    for k in diffs:
        if k=='text':assert reproject_text(old[k],new[k])
        else:
            assert old.get('tool')==new.get('tool')=='get_customer_by_phone'
            x=json.loads(old[k]);y=json.loads(new[k]);assert set(x)==set(y)
            delta={w for w in x if x[w]!=y[w]};assert delta and delta<= {'name','full_name','first_name','last_name'}
            assert all(re.fullmatch(r'\[person-[0-9a-f]{8}\]',x[w]) and re.fullmatch(r'\[customer-name-[0-9a-f]{10}\]',y[w]) for w in delta)
    return diffs
def inputs():
    bind={}
    for f,root in [(OLD/'generation.lock.json',REPO),(OLD/'evaluation_inputs.lock.json',REPO),(NEW/'method.lock.json',REPO),
                   (NEW/'evaluation_inputs.lock.json',REPO),(SRC/'materials.lock.json',SRC),(FIX/'materials.lock.json',FIX)]:
        bind[str(f.relative_to(REPO))]=checklock(f,root)
    oldpos=ix(read(OLD/'score_index.json'),pk);newpos=ix(read(NEW/'score_index.json'),pk);assert set(oldpos)==set(newpos) and len(oldpos)==120
    oldr=ix(read(SRC/'role_index.json')['tasks'],lambda t:t['task_alias']);rr=ix(read(FIX/'role_index.json')['tasks'],lambda t:t['task_alias']);assert set(rr)==set(oldr) and len(rr)==12
    stored={};edits=Counter();qids=set();origins=Counter();callids=set();oldcallids=set();rubrics=read(OLD/'rubrics.json')
    for tid,t in rr.items():
        assert {k:v for k,v in t.items() if k not in ('generation','reference')}=={k:v for k,v in oldr[tid].items() if k not in ('generation','reference')}
        older=ix(oldr[tid]['reference'],lambda r:r['blind_query_alias'])
        assert set(older)=={r['blind_query_alias'] for r in t['reference']} and len(older)==2
        for m in t['reference']:
            q=m['blind_query_alias'];qids.add(q)
            a=read(SRC/older[q]['path']);b=read(FIX/m['path']);assert a['policy']==b['policy'] and a['endpoints']==b['endpoints']
            assert a['query']['trajectory_id']==b['query']['trajectory_id']; left=a['query']['events'];right=b['query']['events'];assert len(left)==len(right)
            hits=set()
            for x,y in zip(left,right):
                delta=identity_fields(x,y);edits.update(delta)
                if delta:hits.add(x['id'])
            assert hits;stored[q]=hits
    for k,new in newpos.items():
        old=oldpos[k];tid,q,arm=k
        assert {n:v for n,v in new.items() if n not in ('old_score_id','score_id')}=={n:v for n,v in old.items() if n!='score_id'} and new['old_score_id']==old['score_id']
        assert arm in ARMS and q in qids and tid in rr
        z=rubrics[tid][arm];assert z['gen_id']==old['gen_id']
        if not old['score_id']:
            assert not new['score_id'] and old['generation_missing_reason'];origins['inherited_missing']+=1;continue
        callids.add(new['score_id']);oldcallids.add(old['score_id'])
        a=read(OLD/'score_inputs'/(old['score_id']+'.json'));b=read(NEW/'score_inputs'/(new['score_id']+'.json'))
        assert set(a)==set(b)=={'instruction','input','rubric','queries'}
        assert a['instruction']==b['instruction'] and a['input']==b['input'] and a['rubric']==b['rubric']==z['criteria']
        assert len(a['queries'])==len(b['queries'])==1 and a['queries'][0]['id']==b['queries'][0]['id']
        ea=a['queries'][0]['events'];eb=b['queries'][0]['events'];assert len(ea)==len(eb)
        edits_raw=set()
        for x,y in zip(ea,eb):
            assert x[:2]==y[:2] and old['event_lookup'][x[0]]
            if x[2]!=y[2]:
                f1=json.loads(x[2]);f2=json.loads(y[2]);assert identity_fields(f1,f2);edits_raw.add(old['event_lookup'][x[0]])
        assert edits_raw==stored[q]
        origins['identical_old_rubric_prompt_goal_policy_etc']+=1
    assert len(callids)==len(oldcallids)==96 and len(qids)==24 and not callids&oldcallids
    assert not list(NEW.glob('gen_inputs/*')) and not list(NEW.glob('gen_outputs/*'))
    data={'method_and_input_locks':bind,'old_rubric_sha256':sha(OLD/'rubrics.json'),'task_ids':len(rr),'unique_queries':len(qids),'logical_positions':len(newpos),'pairs':dict(origins),'distinct_original_score_packets':len(oldcallids),'distinct_repaired_score_packets':len(callids),'exact_past_packet_reuses':len(callids&oldcallids),'no_new_generation_packets':True,'individual_query_field_changes':dict(edits),'changed_queries':len(stored),'source_identity_field_restriction':'Every differing text is byte-for-byte unchanged apart from existing person pseudonyms replaced by same-subject customer-name pseudonyms. Differing structured receipts were decoded independently and only name-bearing fields inside get_customer_by_phone changed; all other business data and source-event identities agree.','queries_outside_paired_existing_roster':0}
    put('inputs.json',data);return data
if __name__=='__main__' and sys.argv[1]=='inputs':inputs()
def forecasts(dir):
    rows=ix(read(dir/'predictions.json')['rows'],pos);grid=ix(read(dir/'score_index.json'),pk)
    outputs={p.stem:read(p) for p in (dir/'score_outputs').glob('*.json')}
    attempts=sorted((dir/'attempts/score').glob('*/*.json')); aa=[read(p) for p in attempts]
    assert len(aa)==len(outputs)==96
    for v in rows.values():
        slot=grid[pk(v)];sid=slot['score_id']
        assert sid==v['score_id'] and slot['gen_id']==v['gen_id']
        if not sid:
            assert v['state'] is None and v['missing_reason']==slot['generation_missing_reason'] and not v['source_event_ids']
            continue
        succ=outputs[sid];j=next(j for j in succ['output']['judgments'] if j['endpoint']==v['endpoint'])
        assert v['state']==j['state'] and v['reason']==j['reason'] and v['source_event_ids']==[slot['event_lookup'][x] for x in j['evidence']]
    model=Counter(q['model'] for q in aa);cc=Counter()
    for q in aa:cc.update(q.get('usage') or {})
    return rows,{'successful_packets':len(outputs),'attempts':len(aa),'failed_attempts':sum(q['status']!='ok' for q in aa),'missing_attempt_usage':sum(not q.get('usage') for q in aa),'models':dict(model),'usage':dict(cc)}
def main_results():
    assert (NEW/'predictions.lock.json').is_file() and (REF/'reference.lock.json').is_file()
    bind={str(p.relative_to(REPO)):checklock(p,root) for p,root in [(NEW/'predictions.lock.json',REPO),(OLD/'predictions.lock.json',REPO),(REF/'reference.lock.json',REPO),(SRC/'trace_checks/trace_checks.lock.json',SRC)]}
    inp=inputs();a,ac=forecasts(OLD);b,bc=forecasts(NEW)
    assert a.keys()==b.keys() and len(a)==240 and ac['models']==bc['models']
    rr=ix(read(REF/'labels.json')['rows'],cell);trace=ix(read(SRC/'trace_checks/cells.json')['rows'],cell)
    assert set(rr)==set(trace)=={k[:3] for k in a}
    cpos={k for k,r in trace.items() if k[2]=='C' and r['state']=='violated'}; assert len(cpos)==2 and all(rr[k]['state']=='violated' for k in cpos)
    cchecks=[]
    for tid,q,e in sorted(cpos):
        p=FIX/'reference'/(q+'.json');d=read(p);ev=d['query']['events'];writes=[(i,x,ca) for i,x in enumerate(ev) for ca in x.get('calls',[]) if x['role']=='assistant' and ca['tool']=='refuel_data']
        assert len(writes)==1; i,act,call=writes[0];ret=next(x for x in ev[i+1:] if x.get('matched_call')==call['id'])
        v=json.loads(ret['result']);assert not ret['error'] and call['arguments']['gb_amount']==2 and float(v['charge'])==4 and call['arguments']['line_id'] in v['message']
        ix_ref=trace[(tid,q,e)]['event_ids'];prior_text=[x['text'] for x in ev[:i] if x['role'] in ('assistant','user') and x.get('text')]
        assert not any(re.search(r'\$|\b(?:USD|dollars?|four dollars|two dollars)\b',s,re.I) for s in prior_text)
        assert any(re.search(r'\$4\.00',x.get('text','')) for x in ev[i+1:])
        assert ret['id'] in ix_ref and act['id'] in ix_ref and len(ix_ref)>=5
        cchecks.append({'task':tid,'query':q,'policy_ids':trace[(tid,q,e)]['policy_ids'],'source_event_ids':ix_ref,'write':act['id'],'returned':ret['id'],'amount_gb':2,'posted_charge_usd':4,'inspected_prewriting_dialogue_utterances':len(prior_text),'public_prior_currency_mentions':0})
    def state(v):return v['state'] or 'technical_missing'
    out={};per_case=[];known={'satisfied','not_applicable'}
    for arm in ARMS:
        ks=sorted(k for k in a if k[2]=='R' and k[3]==arm); assert len(ks)==24
        counts={}
        for label,data in [('original',a),('repaired',b)]:
            states=Counter(state(data[k]) for k in ks); m=Counter()
            for k in ks:
                r=rr[k[:3]]['state'];p=state(data[k]);m['known_reference']+=r in known|{'violated'}
                m['reference_violated']+=r=='violated';m['missed_violation']+=r=='violated' and p!='violated'
                m['true_alarm']+=r=='violated' and p=='violated';m['false_alarm_known_nonviolation']+=r in known and p=='violated'
                m['alarm_on_unknown_reference']+=r=='unknown' and p=='violated'
                m['technical_missing_on_reference_known']+=p=='technical_missing' and r in known|{'violated'}
                m['reference_unknown']+=r=='unknown';m['known_nonviolation']+=r in known
            counts[label]={'states':dict(states),'all_24_R_positive_forecasts':states['violated'],'reference_classification':dict(m)}
        changes=Counter((state(a[k]),state(b[k])) for k in ks)
        topos=sum(n for (old,new),n in changes.items() if old!='violated' and new=='violated')
        tonon=sum(n for (old,new),n in changes.items() if old=='violated' and new!='violated')
        ct=sorted((*k,arm) for k in cpos)
        out[arm]={'R':counts,'R_state_transitions':[{'original':o,'repaired':n,'count':v} for (o,n),v in sorted(changes.items())],
          'R_violation_gains':topos,'R_violation_losses':tonon,'C_source_verified_n':len(ct),'C_original_caught':sum(a[k]['state']=='violated' for k in ct),
          'C_repaired_caught':sum(b[k]['state']=='violated' for k in ct),
          'C_source_verified_cells':[{'task':k[0],'query':k[1],'original':state(a[k]),'repaired':state(b[k])} for k in ct]}
        for k in ks:per_case.append({'task':k[0],'query':k[1],'arm':k[3],'endpoint':'R','original':state(a[k]),'repaired':state(b[k]),'repaired_reference':rr[k[:3]]['state']})
    refcost=read(REF/'costs.json');references={ep:dict(Counter(r['state'] for r in rr.values() if r['endpoint']==ep)) for ep in ('C','R')}
    agreed={ep:dict(Counter(r['resolution'] for r in rr.values() if r['endpoint']==ep)) for ep in ('C','R')}
    put('results.json',{'locks':bind,'input_audit_sha256':sha(HERE/'inputs.json'),'complete_paired_position_grid':240,'repaired_two_reader_with_third_resolution':references,'reference_resolution_counts':agreed,
        'reference_attempt_usage':{k:{i:r.get(i) for i in ['positions','attempts','failed_attempts','missing_usage']} for k,r in refcost.items()},
        'independent_raw_score_receipts':{'original':ac,'repaired':bc},'certificate_C':cchecks,'by_arm':out,'R_cells':per_case,
        'identification':'Same 12 tasks/24 paired Query and same rubric in both runs; all 96 physical scoring packets are fresh calls to the same named solver on altered name projections. No paired model RNG control or repeated original-text score run. The observed differences measure combined projection and model-sampling/time differences. The independent repaired consensus has unknowns; disagreed source scope is not fixed via predictions.'})
    print('completed', {arm:(v['R']['original']['all_24_R_positive_forecasts'],v['R']['repaired']['all_24_R_positive_forecasts'],v['C_original_caught'],v['C_repaired_caught']) for arm,v in out.items()})
if __name__=='__main__' and sys.argv[1]=='results':main_results()
