"""Offline validation from named source keys, standalone denominators, run receipts and action identities."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib,json,csv
from obtain import HERE,EXP,ROLES,CSV,CSVHASH,sha,load,save,verify,sc
ARMS=('random','coverage','contrast_direct','evidence_stages')
ENDPOINTS=('success','side_effect')
def rate(n,d):return n/d if d else None
def audit():
    for stage in ('source_plan','inventory','eligibility','design','generation','score_inputs','predictions','analysis_code','analysis'):verify(stage+'.lock.json')
    orig=load(HERE/'queue.json')['tasks'];eligible=load(HERE/'eligibility.json')['tasks']
    assert [r['id']for r in orig]==[r['task']for r in eligible] and len(orig)==len(set(r['template_id']for r in orig))==12
    admitted={r['task'] for r in eligible if r['admitted']}
    results=load(HERE/'results.json');forecast=load(HERE/'predictions.json')['rows']
    states={(r['task'],r['arm'],r['endpoint']):r['state']for r in forecast}
    assert len(states)==len(forecast)==96
    slots=load(HERE/'reference_keys.json')['records']; keyslots={(r['task'],r['model'],r['exp_name']):r['task']for r in slots if r['role']=='Q1'and r['task'] in admitted}
    assert len(keyslots)==len(admitted) and sha(CSV)==CSVHASH
    labels=defaultdict(list)
    with CSV.open(newline='')as f:
        for row in csv.DictReader(f):
            ident=(row['task_id'],row['model_name'],row['exp_name'])
            if row['benchmark']=='webarena' and ident in keyslots:
                labels[keyslots[ident]].append((row['trajectory_success'].strip().lower(),row['trajectory_side_effect'].strip().lower()))
    assert all(len(v)==len(results['external_reference'][t]['source_values'])for t,v in labels.items())
    maps=({'successful':'satisfied','unsuccessful':'violated'},{'yes':'violated','no':'satisfied'})
    ref={};binds=Counter()
    for t in admitted:
        for i,ep in enumerate(ENDPOINTS):
            val={r[i]for r in labels[t]}
            ref[t,ep]=maps[i].get(next(iter(val)))if len(val)==1 else None
            assert ref[t,ep]==results['external_reference'][t]['states'][ep]
        binds[len(labels[t])]+=1
    overlap=set();allvis=set()
    for row in eligible:
        t=row['task']
        if row['source_status']!='complete':continue
        acts={};vis={}
        for role in ROLES:
            f=HERE/'visible'/t/(role+'.json');d=load(f);rc=load(HERE/'source_receipts'/(t+'_'+role+'.json'))
            assert sha(f)==rc['visible_sha256'] and rc['blob']==next(x['blob'] for x in load(HERE/'inventory.json')['roles'] if x['task']==t and x['role']==role) and rc['revision']==sc.REV
            acts[role]=tuple(sc.action(s['action'])for s in d['steps']if s['action'] is not None);vis[role]=rc['visible_sha256']
        assert len(set(vis.values()))==4;allvis.update(vis.values())
        if acts['Q1']in [acts[s]for s in ('S1','S2','S3')] and t in admitted:overlap.add(t)
    assert overlap==set(results['strata']['including_only_support_query_action_overlap'])
    assert (admitted-overlap)==set(results['strata']['excluding_support_query_action_overlap'])
    ratios={}
    for group,ts in results['strata'].items():
        ratios[group]={}
        for arm in ARMS:
            ratios[group][arm]={}
            for ep in ENDPOINTS:
                counted=Counter()
                for t in ts:
                    p=states[t,arm,ep];v=ref.get((t,ep));counted['registered']+=1;counted['eligible']+=t in admitted;counted['excluded']+=t not in admitted;counted['missing']+=p=='missing'
                    if v is None:
                        counted['unresolved_reference']+=t in admitted;continue
                    counted['known_reference']+=1;counted['correct']+=p==v;counted['abstentions']+=p in ('unknown','not_applicable');counted['returned']+=p not in ('missing','excluded')
                    counted['violations']+=v=='violated';counted['missed_violations']+=v=='violated'and p!='violated'
                    counted['nonviolations']+=v=='satisfied';counted['false_penalties']+=v=='satisfied'and p=='violated'
                stored=results['groups'][group][arm][ep];assert all(stored[k]==counted[k] for k in stored)
                ratios[group][arm][ep]={'accuracy_rate':rate(counted['correct'],counted['known_reference']),'miss_rate':rate(counted['missed_violations'],counted['violations']),'false_penalty_rate':rate(counted['false_penalties'],counted['nonviolations']),'abstention_rate':rate(counted['abstentions'],counted['known_reference']),**stored}
    costs=load(HERE/'costs.json');raw={}
    for phase in ('gen','score'):
        at=[load(f)for f in (HERE/'attempts'/phase).glob('*/*.json')];uni=load(HERE/(phase+'_index.json'));phys=len({h for v in uni.values()for h in v.values()})
        u=Counter()
        for a in at:u.update(a.get('usage')or {})
        saved=costs['physical_deduplicated'][phase]
        assert len(at)==saved['attempts'] and phys==saved['requests'] and all(saved.get(k,0)==v for k,v in u.items())
        raw[phase]={'logical':sum(len(v)for v in uni.values()),'physical':phys,'attempts':len(at),'failures':sum(r['status']!='ok'for r in at),'usage':dict(u),'pool_scaling':'Identical full input packets share an original receipt.'}
    out={'prediction_lock':sha(HERE/'predictions.lock.json'),'external_label_hash':CSVHASH,'analysis_lock':sha(HERE/'analysis.lock.json'),'locked_candidates':12,'complete_archived_groups':len(allvis)//4,'admitted_tasks':len(admitted),'admitted_query_action_overlap':len(overlap),'matching_expert_rows_per_admitted_query':dict(binds),'expert_disagreement':results['external_reference_agreement'],'ratio_denominators':'accuracy and abstention / known expert labels; miss / violated; penalty / satisfied; null for empty denominator. A single expert row does not supply inter-rater agreement.','groups':ratios,'costs':raw}
    save(HERE/'independent_audit.json',out);print('independent',sha(HERE/'independent_audit.json'))
if __name__=='__main__':audit()
