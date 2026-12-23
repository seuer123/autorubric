"""Compare the sealed ordinary-web forecasts to source expert annotation consensus."""
from collections import Counter,defaultdict
import csv
import json
import sys
from pathlib import Path

from obtain import SOURCE,HERE,EXP,V1,ROLES,CSV,CSVHASH,need,load,save,sha,key,packed,seal,verify
from execute import ARMS,EP,events,spec,stage_ids,change,runner,payload_bytes,strict,ADDITION,projection
from select_pairs import choose

def expert():
    verify('predictions.lock.json')
    verify('analysis_code.lock.json')
    # Only these dev-unseen, eligible, sealed Q keys can expose reference values.
    # All other rows supply identity fields only during this scan.
    fixed=load(HERE/'reference_keys.json');eligible=set(stage_ids())
    need(sha(CSV)==CSVHASH==fixed['official_source_sha256'],'pinned original CSV')
    ident={(r['task'],r['model'],r['exp_name']):r['task'] for r in fixed['records'] if r['role']=='Q1' and r['task'] in eligible}
    need(len(ident)==len(eligible),'unique reference keys')
    vals=defaultdict(list)
    with CSV.open(newline='') as f:
        for r in csv.DictReader(f):
            if r['benchmark']!='webarena':continue
            t=ident.get((r['task_id'],r['model_name'],r['exp_name']))
            if t:vals[t].append((r['trajectory_success'].strip().lower(),r['trajectory_side_effect'].strip().lower()))
    out={}
    for t in eligible:
        rr=vals[t]
        out[t]={'query':'Q1','annotator_rows':len(rr),'source_values':rr,'states':{}}
        for i,(ep,mapping) in enumerate([('success',{'successful':'satisfied','unsuccessful':'violated'}),('side_effect',{'yes':'violated','no':'satisfied'})]):
            observed={r[i] for r in rr};state=mapping.get(next(iter(observed))) if len(observed)==1 else None
            out[t]['states'][ep]=state
    return out

def bind_and_count():
    g=load(HERE/'gen_index.json');ss=load(HERE/'score_index.json')
    idxrows=[];phys={};logical={arm:{p:Counter() for p in ('gen','score')} for arm in ARMS}
    replay=[];markers=Counter();per_endpoint=defaultdict(Counter)
    for t in stage_ids():
        d={role:load(HERE/'visible'/t/(role+'.json')) for role in ROLES}
        pool=[events(d[r],r) for r in ROLES[:3]]
        select=choose(t,pool);sel=load(HERE/'selection'/(t+'.json'));need(select==sel['selection'],'selector integrity')
        byid={r['trajectory_id']:r for r in pool};raw=events(d['Q1'],'Q1');qq,log=change(raw)
        rawids={e['id'] for e in raw['events']};pe={eid:text for eid,role,text in qq['events']};need(rawids==set(pe),'projection ID coverage')
        markers['events']+=len(rawids);markers['changed_long_observations']+=sum(e['changed'] for e in log)
        for arm in ARMS:
            mode='contrast' if arm in ('contrast_direct','evidence_stages') else arm
            ids=select[mode];need(set(ids)<=set(ROLES[:3]),'support only')
            rule=load(EXP/'scale_v4/protocol.json')['instruction'] if arm=='evidence_stages' else runner.VARIANT['direct']
            expected=dict(instruction=runner.GEN+' '+rule,input=spec(d['S1']['goal'].strip()),support=[projection(byid[x],'web') for x in ids])
            logical[arm]['gen']['input_pool_bytes']+=sel['pool_bytes']
            logical[arm]['gen']['fully_charged_shared_selector_cpu_ns']+=sel['selector_total_cpu_ns']
            for phase in ('gen','score'):
                idx=g if phase=='gen' else ss
                if arm not in idx.get(t,{}):
                    need(phase=='score' and not (HERE/'gen_outputs'/(g[t][arm]+'.json')).exists(),'missing after successful gen')
                    break
                h=idx[t][arm];path=HERE/(phase+'_inputs')/(h+'.json');o=HERE/(phase+'_outputs')/(h+'.json')
                p=load(path);need(key(p)==key(expected)==h and payload_bytes(p)==payload_bytes(expected),'exact request replay')
                at=[load(f) for f in sorted((HERE/'attempts'/phase/h).glob('*.json'))];need(1<=len(at)<=2,'attempt budget')
                c=Counter(requests=1,attempts=len(at),failed_attempts=sum(r['status']=='failed' for r in at),unmetered_attempts=sum(not r['usage'] for r in at),wire_bytes_per_request=len(payload_bytes(p)),wire_bytes_including_retries=len(payload_bytes(p))*len(at))
                for a in at:c.update(a['usage'])
                if o.exists():
                    rec=load(o);result=strict(rec['raw'],phase,p)
                    need(result==rec['output'] and rec['packet_sha256']==h and rec['tool_events']==[] and rec['model_requested']==runner.MODEL and rec['attempt']==len(at) and at[-1]['status']=='ok' and at[-1]['usage']==rec['usage'],'raw receipt/usage')
                else:
                    need(len(at)==2 and all(a['status']=='failed' for a in at),'terminal failure incomplete');result=None
                phys[phase,h]=c;logical[arm][phase].update(c)
                idxrows.append(dict(task=t,arm=arm,phase=phase,request_hash=h,wire_sha256=__import__('hashlib').sha256(payload_bytes(p)).hexdigest(),attempts=at,usage=dict(c)))
                if phase=='gen' and result:expected=dict(instruction=runner.JUDGE+' '+ADDITION,input=spec(d['Q1']['goal'].strip()),rubric=result['criteria'],queries=[qq])
                elif phase=='score' and result:
                    for j in result['judgments']:
                        need(set(j['evidence'])<=rawids,'historical event reference')
                        count=per_endpoint[arm,j['endpoint']];count['predictions']+=1;count['empty_citations']+=int(not j['evidence']);count['citation_occurrences']+=len(j['evidence'])
                        count['citations_in_excerpted_observations']+=sum('[VISIBLE EXCERPT:' in pe[i] for i in j['evidence'])
                        replay.append(dict(task=t,arm=arm,**j))
    stored=load(HERE/'predictions.json')['rows']
    ident=lambda r:(r['task'],r['arm'],r['endpoint'])
    need(len(stored)==len({ident(r) for r in stored})==3*len(ARMS)*len(EP),'complete fixed grid')
    need({ident(r):r for r in replay}=={ident(r):r for r in stored if r['state'] not in ('excluded','missing')},'frozen forecast grid differs')
    costs={phase:sum((v for (ph,h),v in phys.items() if ph==phase),Counter()) for phase in ('gen','score')}
    receipts=[load(p) for p in (SOURCE/'transfer_attempts').glob('*.json')]
    outcost={'per_arm_full_cost':logical,'physical_deduplicated':costs,'job_attempts':idxrows,'source':{'verified_downloaded_raw_bytes':sum(load(p)['acquired_bytes'] for p in (SOURCE/'source_receipts').glob('*.json')),'cumulative_transferred_bytes':sum(r['charged_bytes'] for r in receipts),'http_body_attempts':len(receipts),'source_failed_attempts':sum(r['status']=='failed' for r in receipts),'budget_bytes':600*1024**2,'source_metadata_bytes':load(SOURCE/'inventory.json')['charged_metadata_bytes'],'all_source_body_bytes':load(SOURCE/'followup_acquisition.json')['charged_bytes_including_both_phases']},'actual_selector_process_cpu_ns':sum(load(HERE/'selection'/(t+'.json'))['selector_total_cpu_ns'] for t in stage_ids()),'reference_new_model_calls':0,'scope':'Native model accounting; cached input is a subset of total input. Missing usage cannot be valued as free. CPU measures the combined deterministic selection pass. No currency/annotator-hour billing. HTTP source measure counts response-body bytes, excluding headers.'}
    audit={'projections':markers,'per_arm_endpoint':{a:{ep:per_endpoint[a,ep] for ep in EP} for a in ARMS}}
    return stored,outcost,audit
def stat(rows):
    known=[r for r in rows if r['ref'] is not None];bad=[r for r in known if r['ref']=='violated'];good=[r for r in known if r['ref']=='satisfied']
    return dict(registered=len(rows),eligible=sum(r['admitted'] for r in rows),known_reference=len(known),returned=sum(r['state'] not in ('missing','excluded') for r in known),
                excluded=sum(not r['admitted'] for r in rows),missing=sum(r['state']=='missing' for r in rows),unresolved_reference=sum(r['admitted'] and r['ref'] is None for r in rows),abstentions=sum(r['state'] in ('unknown','not_applicable') for r in known),correct=sum(r['state']==r['ref'] for r in known),violations=len(bad),missed_violations=sum(r['state']!='violated' for r in bad),nonviolations=len(good),false_penalties=sum(r['state']=='violated' for r in good))
def compare(rows,tasks,baseline,ep):
    opts={}
    for a in (baseline,'evidence_stages'):
        opts[a]={r['task']:r for r in rows if r['arm']==a and r['endpoint']==ep and r['task'] in tasks and r['ref'] is not None}
    diff=[];gain=[];loss=[]
    for t,r in opts[baseline].items():
        x=opts['evidence_stages'][t];need(x['ref']==r['ref'],'comparable targets')
        if r['state']!=x['state']:
            diff.append(dict(task=t,reference=r['ref'],baseline=r['state'],candidate=x['state']))
            if x['state']==x['ref']:gain.append(t)
            elif r['state']==r['ref']:loss.append(t)
    return dict(known=len(opts[baseline]),gains=gain,losses=loss,differences=diff)
def main():
    for n in ['analysis_code.lock.json','source_binding.lock.json','eligibility.lock.json','design.lock.json','generation.lock.json','score_inputs.lock.json','predictions.lock.json']:verify(n)
    original,cost,audit=bind_and_count()
    ref=expert()
    admission=load(HERE/'eligibility.json')['tasks'];byid={r['task']:r for r in admission}
    rows=[dict(**r,admitted=byid[r['task']]['admitted'],ref=ref.get(r['task'],{}).get('states',{}).get(r['endpoint'])) for r in original]
    admitted=stage_ids()
    strata={'registered_all':[r['task'] for r in admission],'all_admitted':admitted,'new_source_strict':[r['task'] for r in admission if r['historical_strict']],'including_only_support_query_action_overlap':[t for t in admitted if byid[t]['query_action_overlap']],'excluding_support_query_action_overlap':[t for t in admitted if not byid[t]['query_action_overlap']],'exact_normalized_start_trees':[t for t in admitted if byid[t]['initial_state_tier']=='exact_normalized_tree']}
    groups={name:{a:{ep:stat([r for r in rows if r['task'] in ts and r['arm']==a and r['endpoint']==ep]) for ep in EP} for a in ARMS} for name,ts in strata.items()}
    paired={name:{a:{ep:compare(rows,ts,a,ep) for ep in EP} for a in ARMS[:-1]} for name,ts in strata.items()}
    disagreement={}
    for i,ep in enumerate(EP):
        statuses=Counter()
        for r in ref.values():
            vals=[pair[i] for pair in r['source_values']]
            if not vals: statuses['no_reference']+=1
            elif len(set(vals))>1:statuses['expert_rows_disagree']+=1
            elif r['states'][ep] is None:statuses['nonbinary_or_unresolved']+=1
            elif len(vals)==1:statuses['single_expert_row']+=1
            else:statuses['multiple_rows_unanimous']+=1
        disagreement[ep]=dict(statuses)
    save(HERE/'results.json',dict(rows=rows,groups=groups,strata=strata,paired_contrasts=paired,external_reference=ref,external_reference_agreement=disagreement,external_sha256=CSVHASH))
    save(HERE/'costs.json',cost);save(HERE/'citation_audit.json',audit)
    seal('analysis.lock.json',[HERE/'report.py',HERE/'analysis_code.lock.json',HERE/'results.json',HERE/'costs.json',HERE/'citation_audit.json',HERE/'predictions.lock.json',HERE/'eligibility.lock.json'])
    verify('analysis.lock.json')
    print(json.dumps(groups['registered_all'],ensure_ascii=False))
if __name__=='__main__':main()
