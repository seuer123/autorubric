"""Paired comparisons with original-failure enrichment explicitly isolated. All reads follow predictions lock."""
import math,random
from functools import lru_cache
from statistics import mean
from preflight import *
from verify_receipts import actual,raw_score,required
NEG={'satisfied','not_applicable'}
PAIRS=[('route_evidence','coverage'),('route_evidence','route_direct'),('route_direct','coverage'),('route_evidence','random')]
def count(cells):
    return dict(cells=len(cells),positives=sum(r=='violated' for p,r in cells),nonviolations=sum(r in NEG for p,r in cells),
        misses=sum(r=='violated' and p!='violated' for p,r in cells),false_penalties=sum(r in NEG and p=='violated' for p,r in cells),
        known_reference_exact=sum(r in NEG|{'violated'} and p==r for p,r in cells),reference_unknown=sum(r=='unknown' for p,r in cells),
        reference_missing=sum(r is None for p,r in cells),predicted_na=sum(p=='not_applicable' for p,r in cells),predicted_unknown=sum(p=='unknown' for p,r in cells),
        predicted_missing=sum(p is None for p,r in cells),completed=sum(p is not None for p,r in cells))
def percentile(v,q):
    x=q*(len(v)-1);i=math.floor(x);j=math.ceil(x);return v[i]+(x-i)*(v[j]-v[i])
@lru_cache(maxsize=512)
def ci(nums,seed):
    if len(nums)<2:return None
    if len(set(nums))==1:return [nums[0],nums[0]]
    rng=random.Random(hashlib.sha256(seed.encode()).digest());n=len(nums)
    draws=sorted(sum(rng.choices(nums,k=n))/n for _ in range(5000))
    return [percentile(draws,.025),percentile(draws,.975)]
def tab(pred,truth,group,arms,pairs):
    tasks=sorted({k[0] for k in truth});by={};arm={};co={}
    for a in arms:
        ph=lambda k:(pred[k,a],truth[k])
        by[a]={t:count([ph(k) for k in truth if k[0]==t]) for t in tasks}
        arm[a]=count([ph(k) for k in truth])
    for a,b in pairs:
        z={}
        for title,metric,num,den,sign in [('miss_reduction','miss_rate','misses','positives',-1),('extra_false_penalty','false_penalty_rate','false_penalties','nonviolations',1)]:
            d={t:sign*(by[a][t][num]/by[a][t][den]-by[b][t][num]/by[b][t][den]) for t in tasks if by[a][t][den]}
            v=tuple(d.values());z[title]={'eligible_tasks':len(v),'point':mean(v) if v else None,'interval95':ci(v,'v3-'+group+'-'+metric),'differences':d}
        co[a+'_vs_'+b]=z
    return {'tasks':len(tasks),'cells':len(truth),'counts':arm,'by_task':by,'contrasts':co}
def previous():
    pp=read(ORIG/'predictions.json')['rows'];z={(r['task'],r['query'],r['endpoint'],r['arm']):r for r in pp};assert len(z)==len(pp)==752
    cache={}
    for s in read(ORIG/'score_index.json'):
        i=s['score_id']
        if i and i not in cache:
            cache[i]=raw_score(ORIG,i,read(ORIG/'score_inputs'/(i+'.json')))
        for ep in ('C','R'):
            row=z[s['task'],s['query'],ep,s['arm']]
            if not cache.get(i):assert row['state'] is None and row['missing_reason']
            else:
                j=next(j for j in cache[i]['judgments'] if j['endpoint']==ep)
                assert (row['state'],row['reason'],row['source_event_ids'])==(j['state'],j['reason'],[s['event_lookup'][e] for e in j['evidence']])
    return z
def bounds(truth,ac,bc,metric):
    bins=defaultdict(list)
    for k,r in truth.items():
        if (metric=='miss' and r!='violated') or (metric=='false' and r not in NEG):continue
        def lowhi(v):
            if v is None:return (0,1)
            flag=int(v!='violated' if metric=='miss' else v=='violated');return (flag,flag)
        al,ah=lowhi(ac[k]);bl,bh=lowhi(bc[k])
        bins[k[0]].append((bl-ah,bh-al) if metric=='miss' else (al-bh,ah-bl))
    return [mean(mean(i[j] for i in pairs) for pairs in bins.values()) for j in (0,1)] if bins else None
def matched(expected,published):
    assert expected['counts']=={a:d['counts'] for a,d in published['arms'].items()}
    assert expected['by_task']=={a:d['by_task'] for a,d in published['arms'].items()}
    for ab,z in expected['contrasts'].items():
        assert all(r[k]==published['contrasts'][ab][m][k] for m,r in z.items() for k in ('point','interval95'))
def main():
    new,slots=actual();old=previous()
    assert old.keys()==new.keys()
    kfun=lambda r:tuple(r[s] for s in ('task','query','endpoint'))
    role={r['task_alias']:r for r in read(MAT/'role_index.json')['tasks']}
    ref={kfun(r):r for r in read(REF/'labels.json')['rows']};assert len(ref)==188
    frozen={k:r['state'] for k,r in sorted(ref.items())}
    witness={kfun(r):r['witness']['state'] for r in read(REF.parent/'source_checks.formal.json')['rows'] if r['witness']}
    scope={(r['task'],r['query']):r for r in read(OLD_SCOPE/'score_index.json')}
    exposed=set(scope);available={k for k,v in scope.items() if v['conditions']['aligned_R']}
    assert len(exposed)==32 and len(available)==30 and available<=exposed
    missing_tasks={k[0] for k in new if k[-1] in ('route_evidence','coverage') and new[k]['state'] is None}
    original_missing_tasks={k[0] for k in old if k[-1] in ('route_evidence','coverage') and old[k]['state'] is None}
    flags={k:{'crossover_tag':scope[k[:2]]['tags'][k[2]] if k[:2] in exposed else None,
              'ref':v,'witness':witness.get(k),'reader1':ref[k]['reader_states'].get('first'),'reader2':ref[k]['reader_states'].get('second')} for k,v in frozen.items()}
    regions={'consensus':frozen,'C':{k:r for k,r in frozen.items() if k[2]=='C'},'R':{k:r for k,r in frozen.items() if k[2]=='R'},
        'outside_previous_crossover':{k:r for k,r in frozen.items() if k[:2] not in exposed},
        'outside_previous_crossover_R':{k:r for k,r in frozen.items() if k[:2] not in exposed and k[2]=='R'},
        'outside_physically_reused_crossover_R':{k:r for k,r in frozen.items() if k[:2] not in available and k[2]=='R'},
        'inside_historical_crossover_R':{k:r for k,r in frozen.items() if k[:2] in exposed and k[2]=='R'},
        'historical_coverage_miss_R':{k:r for k,r in frozen.items() if k[2]=='R' and r=='violated' and old[*k,'coverage']['state']!='violated'},
        'historical_coverage_false_R':{k:r for k,r in frozen.items() if k[2]=='R' and r in NEG and old[*k,'coverage']['state']=='violated'},
        'historical_coverage_miss_R_with_rubric':{k:r for k,r in frozen.items() if k[2]=='R' and r=='violated' and old[*k,'coverage']['state']!='violated' and old[*k,'coverage']['gen_id'] is not None and next(s['score_id'] for s in slots if (s['task'],s['query'],s['arm'])==(*k[:2],'coverage')) is not None},
        'source_witness':witness,'complete_aligned':{k:r for k,r in frozen.items() if k[0] not in missing_tasks},
        'complete_old_and_aligned':{k:r for k,r in frozen.items() if k[0] not in (missing_tasks|original_missing_tasks)}}
    regions['remaining_after_old_coverage_miss_R']={k:r for k,r in regions['R'].items() if k not in regions['historical_coverage_miss_R']}
    for d in ('airline','retail'):
        regions[d]={k:r for k,r in frozen.items() if role[k[0]]['source_task'].split('-')[1]==d}
    for j in ('first','second'):
        regions['reader_'+j]={k:r['reader_states'].get(j) for k,r in ref.items()}
    assert set(regions['historical_coverage_miss_R'])=={k for k,f in flags.items() if k[2]=='R' and f['crossover_tag']=='historical_miss'}
    both={};simple={}
    for st,p in [('original',old),('aligned',new)]:
        simple[st]={((t,q,e),a):r['state'] for (t,q,e,a),r in p.items()}
        both[st]={g:tab(simple[st],ts,'replay-'+st+g,ARMS,PAIRS) for g,ts in regions.items() if ts}
    within={}
    for a in ARMS:
        ds={(k,st):simple[st][k,a] for k in frozen for st in ('original','aligned')}
        within[a]={g:tab(ds,ts,'within-'+a+g,('aligned','original'),[('aligned','original')]) for g,ts in regions.items() if ts}
    newA=simple['aligned']
    br={m:bounds(frozen,{k:newA[k,'route_evidence'] for k in frozen},{k:newA[k,'coverage'] for k in frozen},m) for m in ('miss','false')}
    rows=[]
    for k,v in frozen.items():
        rows.append({'task':k[0],'source_task':role[k[0]]['source_task'],'family':role[k[0]]['family'],'query':k[1],'endpoint':k[2],**flags[k],
            'aligned_scope_crossover_attempted':k[:2] in available,'arms':{a:{'original':old[*k,a]['state'],'aligned':new[*k,a]['state'],
            'original_missing_reason':old[*k,a]['missing_reason'],'aligned_missing_reason':new[*k,a]['missing_reason'],
            'original_score_id':old[*k,a]['score_id'],'aligned_score_id':new[*k,a]['score_id'],'original_evidence_ids':old[*k,a]['source_event_ids'],'aligned_evidence_ids':new[*k,a]['source_event_ids']} for a in ARMS}})
    save('joined_cells.json',{'rows':rows})
    save('independent_statistics.json',{'stages':both,'within_arm_by_exposure':within,'aligned_unknown_missing_extrema_for_primary_pair':br,
       'region_cell_counts':{k:len(r) for k,r in regions.items()},'old_scope_preselected_queries':len(exposed),'old_scope_receipted':len(available),'historical_R_false_penalty_region_is_empty':not regions['historical_coverage_false_R']})
    if (NEW/'analysis.lock.json').is_file():
        verify(NEW/'analysis.lock.json',REPO);report=read(NEW/'results.json')
        for st,v in report['analyses'].items():
            for g,z in v.items():matched(both[st][g],z)
        for a,x in report['within_arm_old_to_aligned'].items():
            for g,z in x.items():matched(within[a][g],z)
        assert all(br[m]==report['missing_bounds'][m]['range_on_fixed_known_reference'] for m in br)
        save('external_crosscheck.json',{'results_sha':h(NEW/'results.json'),'analysis_lock':h(NEW/'analysis.lock.json'),'all_original_aligned_and_within_arm_published_counts_intervals_bounds_match':True})
    return both,within,br
if __name__=='__main__':main()
