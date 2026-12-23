"""Independently link archived reader outputs to evidence and fixed-denominator estimates."""
from audit import *
import math,random
NEG={'satisfied','not_applicable'}

def labels(role,events,policy):
    d=COHORT/'reference'/role;plan=read(d/'plan.json');s=read(d/'labels.json')
    assert s['plan_sha256']==fsha(d/'plan.json')
    extracted={}
    for name,h in plan['input_files'].items():
        p=d/'inputs'/name;assert fsha(p)==h
        raw=read(d/'outputs'/name);assert raw['packet_sha256']==h
        t,q=plan['ids'][p.stem]
        for r in raw['rows']:
            assert r['task_id']==p.stem and r['trajectory_id']==q
            assert r['event_ids'] and set(r['event_ids'])<=events[t,q].keys() and r['policy_ids'] and set(r['policy_ids'])<=policy[t,q].keys()
            k=t,q,r['endpoint'];assert k not in extracted;extracted[k]={**r,'task_id':t}
    assert len(extracted)==len(s['rows'])==72 and all(extracted[r['task_id'],r['trajectory_id'],r['endpoint']]==r for r in s['rows'])
    return extracted

def rate(n,d):
    return n/d if d else None

def summarize(cells):
    n=len(cells);pos=sum(r=='violated' for s,r in cells);neg=sum(r in NEG for s,r in cells)
    miss=sum(r=='violated' and s!='violated' for s,r in cells);fp=sum(r in NEG and s=='violated' for s,r in cells)
    return {'cells':n,'positives':pos,'nonviolations':neg,'misses':miss,'false_penalties':fp,
      'predicted_unknown':sum(s=='unknown' for s,r in cells),'predicted_na':sum(s=='not_applicable' for s,r in cells),'predicted_missing':sum(s is None for s,r in cells),
      'reference_unknown':sum(r=='unknown' for s,r in cells),'reference_missing':sum(r is None for s,r in cells),
      'known_reference_exact':sum(s==r and r in NEG|{'violated'} for s,r in cells),'completed':sum(s is not None for s,r in cells)}

def quant(vals,f):
    x=f*(len(vals)-1);lo=math.floor(x);hi=math.ceil(x);return vals[lo]+(x-lo)*(vals[hi]-vals[lo])

def diff(arr,seed):
    if not arr:return {'tasks':0,'point':None,'interval95':None}
    v=list(arr.values());ci=None
    if len(v)>=2:
        if len(set(v))==1:ci=[v[0],v[0]]
        else:
            rng=random.Random(sha256(seed.encode()).digest())
            draws=sorted(sum(rng.choices(v,k=len(v)))/len(v) for _ in range(5000))
            ci=[quant(draws,.025),quant(draws,.975)]
    return {'tasks':len(arr),'point':mean(v),'interval95':ci,'task_differences':arr,
            'interval_method':'5000 task-paired empirical bootstrap, two-sided percentile; constant observed differences yield degenerate descriptive limits.'}

def slice_analysis(name,ep,lab,pred):
    ks=sorted(k for k in lab if ep=='all' or k[2]==ep);tasks=sorted({k[0] for k in ks})
    by={};out={}
    for a in ARMS:
        p=lambda k: (pred[k[0],k[1],a,k[2]]['state'],lab[k])
        by[a]={t:summarize([p(k) for k in ks if k[0]==t]) for t in tasks}
        total=summarize([p(k) for k in ks]);macro={}
        for name_metric,n,d in [('miss_rate','misses','positives'),('false_penalty_rate','false_penalties','nonviolations')]:
            vals=[r[n]/r[d] for r in by[a].values() if r[d]]
            macro[name_metric]=mean(vals) if vals else None
        out[a]={'counts':total,'task_macro':macro,'by_task':by[a]}
    contrasts={}
    for a,b in PAIRS:
        res={}
        for dim,num,den,sign,metric in [('miss_reduction','misses','positives',-1,'miss_rate'),('extra_false_penalty','false_penalties','nonviolations',1,'false_penalty_rate')]:
            arr={t:sign*(by[a][t][num]/by[a][t][den]-by[b][t][num]/by[b][t][den]) for t in tasks if by[a][t][den]}
            res[dim]=diff(arr,'v3-v9-'+name+ep+'-'+metric)
        contrasts[a+'_vs_'+b]=res
    return {'tasks':len(tasks),'cells':len(ks),'arms':out,'contrasts':contrasts}

def results(events,policy,pred,bytask):
    first=labels('primary',events,policy);repeat=labels('repeat',events,policy)
    r1={k:r['state'] for k,r in first.items()};r2={k:r['state'] for k,r in repeat.items()}
    agreed={k:r1[k] if r1[k]==r2[k] else 'unknown' for k in r1}
    field=EXP/'scale_v6_dev/field_audit';verify_lock(field/'delivery.lock.json',field)
    witness={(r['task'],q['query_id'],ep):q['endpoint'][ep] for r in read(field/'fields.json') for q in r['queries'] for ep in ('C','R') if q['endpoint'][ep]}
    assert set(witness)<=r1.keys()
    complete={t for t in bytask if all(pred[k[0],k[1],a,k[2]]['state'] is not None for k in r1 if k[0]==t for a in ('candidate','coverage'))}
    strata={'primary':r1,'repeat':r2,'agreement':agreed,'source_witness':witness,
      'complete_paired':{k:r for k,r in r1.items() if k[0] in complete},'changed_pairs_only':{k:r for k,r in r1.items() if bytask[k[0]]},
      'unchanged_pairs_only':{k:r for k,r in r1.items() if not bytask[k[0]]}}
    metrics={n:{ep:slice_analysis(n,ep,rs,pred) for ep in ('all','C','R') if any(ep=='all' or k[2]==ep for k in rs)} for n,rs in strata.items()}
    changes=[];matrix=[]
    for k in sorted(r1):
        t,q,ep=k
        rows={a:pred[t,q,a,ep] for a in ARMS};matrix.append({'task':t,'query':q,'endpoint':ep,'different_pair':bytask[t],
         'primary':r1[k],'repeat':r2[k],'independent_field_source':witness.get(k),'states':{a:v['state'] for a,v in rows.items()}})
        if rows['candidate']['state']==rows['coverage']['state']:continue
        ev=events[t,q];states={a:rows[a]['state'] for a in ARMS}
        ids=set(first[k]['event_ids'])|set(repeat[k]['event_ids'])|set().union(*(r['source_event_ids'] for r in rows.values()))
        pids=set(first[k]['policy_ids'])|set(repeat[k]['policy_ids'])
        changes.append({'task':t,'query':q,'endpoint':ep,'different_pair':bytask[t],'material':str((COHORT/'scoring'/(t+'.json')).relative_to(REPO)),
          'primary_reader':first[k],'repeat_reader':repeat[k],'independent_field_source':witness.get(k),
          'judgments':{a:{n:r[n] for n in ('state','reason','source_event_ids','missing_reason','score_id')} for a,r in rows.items()},
          'source_evidence_sha256':{i:key(ev[i]) for i in sorted(ids)},'policy_sha256':{i:key(policy[t,q][i]) for i in sorted(pids)}})
    peak=metrics['primary']['all']['contrasts']
    che=peak['candidate_vs_coverage']
    d=che['miss_reduction']['point'];h=che['extra_false_penalty']['point']
    others=[peak['candidate_vs_'+a]['miss_reduction']['point'] for a in ('same_pair_generic','coverage_structured')]
    gate=all(i is not None for i in [d,h]+others) and d>=.05 and h<=.02 and all(i>0 for i in others)
    save('paired_reconstruction.json',{'results':metrics,'numeric_only_gate':gate,'primary_repeat_disagreements':dict(Counter(k[2] for k in r1 if r1[k]!=r2[k])),
     'comparison_boundaries':['Selection can contribute only among changed pairs. Same packet hash implies the same physical model outcome, not a second independent observation.','A generator contrast includes prompting, output format, deterministic rendering and fresh response randomness; no separate causal estimate for any one ingredient.','Time and scope alignment across arms allow a within-run comparison. Development previously examined these 18 tasks. Old-trial results do not give a cross-scope counterfactual.'],
     'reference_bindings':{str(p.relative_to(REPO)):fsha(p) for p in (COHORT/'reference/primary/labels.json',COHORT/'reference/repeat/labels.json',field/'delivery.lock.json',NEW/'predictions.lock.json')}})
    save('paired_cells.json',{'rows':matrix,'discrepancies_with_bound_sources':changes})
    return metrics,gate

def compare_external(metrics):
    ext=NEW/'analysis.lock.json'
    if not ext.is_file():return False
    verify_lock(ext,REPO);published=read(NEW/'results.json')
    for n,group in published['analyses'].items():
        for ep,body in group.items():
            estimate=metrics[n][ep]
            assert body['cells']==estimate['cells'] and body['tasks']==estimate['tasks']
            for a in ARMS:
                assert body['arms'][a]['counts']==estimate['arms'][a]['counts'] and body['arms'][a]['by_task']==estimate['arms'][a]['by_task']
                for m in ('miss_rate','false_penalty_rate'):assert body['arms'][a]['task_macro'][m]==estimate['arms'][a]['task_macro'][m]
            for a,p in body['contrasts'].items():
                for m,v in p.items():
                    x=estimate['contrasts'][a][m];assert x['point']==v['point'] and x['interval95']==v['interval95'] and x['tasks']==v['paired_tasks']
    save('published_crosscheck.json',{'analysis_lock_sha256':fsha(ext),'all_strata_points_intervals_cell_counts_matched':True})
    return True
