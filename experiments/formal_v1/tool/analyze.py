"""Join locked predictions to locked reference inventories on the entire fixed tool roster."""
from collections import Counter, defaultdict
from pathlib import Path
import random
from statistics import mean
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import check_lock, evaluate, load, save, sha
from paired_analysis import percent_rank

ARMS=('random','coverage','route_direct','route_evidence')
PAIRS=[('route_evidence','coverage'),('route_evidence','random'),('route_evidence','route_direct'),('route_direct','coverage')]

def uncertainty(deltas, families, harm):
    by=defaultdict(list)
    for t,g in families.items():
        by[g]
        if t in deltas:by[g].append(deltas[t])
    blocks=sorted(by)
    vals=list(deltas.values())
    pts={}
    for unit in ('task','family'):
        rng=random.Random('formal-v1-paired-'+unit+str(harm))
        draws=[]
        if vals:
            for _ in range(5000):
                sample=rng.choices(vals,k=len(vals)) if unit=='task' else [x for g in rng.choices(blocks,k=len(blocks)) for x in by[g]]
                if sample:draws.append(mean(sample))
        draws.sort()
        intervals=[percent_rank(draws,p) for p in (.025,.95,.975)] if draws else [None]*3
        pts[unit]={'interval95':[intervals[0],intervals[2]],'upper_one_sided95':intervals[1],
                   'resamples':len(draws),'nondegenerate':bool(draws) and draws[0]!=draws[-1]}
        if vals and max(vals)==min(vals)==0 and harm:
            # Among eligible independent units, zero observed nonzero differences. With |D|<=1,
            # upper-bounding P(D>0) upper-bounds E[D]. Family counts are diagnostic only.
            n=len(vals) if unit=='task' else sum(bool(v) for v in by.values())
            pts[unit]['zero_discordance_exact_upper_probability']=1-.05**(1/n)
    return pts

def analyze():
    formal=HERE.parent
    check_lock(formal/'design.lock.json',REPO)
    for lock in ('design','generation','evaluation_inputs','predictions'):
        check_lock(HERE/'study'/(lock+'.lock.json'),REPO)
    for lock in ('inputs','first_readings','reference'):
        check_lock(HERE/'reference/study'/(lock+'.lock.json'),REPO)
    rows=load(HERE/'materials/role_index.json')['tasks']
    families={r['task_alias']:r['family'] for r in rows}
    grid={(r['task_alias'],q['blind_query_alias'],ep) for r in rows for q in r['reference'] for ep in ('C','R')}
    def key(r):return (r['task'],r['query'],r['endpoint'])
    evidence=load(HERE/'reference/study/labels.json')['rows']
    forecasts=load(HERE/'study/predictions.json')['rows']
    ref={key(r):r['state'] for r in evidence}
    pred={(key(r),r['arm']):r for r in forecasts}
    assert len(rows)==47 and len(evidence)==len(grid)==188 and set(ref)==grid
    assert len(forecasts)==752 and set(pred)=={(k,a) for k in grid for a in ARMS}
    analyses={}
    for label,subset in [('consensus',ref),('C',{k:v for k,v in ref.items() if k[2]=='C'}),
                         ('R',{k:v for k,v in ref.items() if k[2]=='R'}),
                         ('applicable_only',{k:v for k,v in ref.items() if v in ('satisfied','violated')}),
                         ('reader_first',{key(r):r['reader_states'].get('first') for r in evidence}),
                         ('reader_second',{key(r):r['reader_states'].get('second') for r in evidence}),
                         ('no_applicable_event',{key(r):r['direct_empty_inventory_state'] for r in evidence if r['direct_empty_inventory_state']})]:
        if subset:analyses[label]=evaluate(pred,subset,ARMS,PAIRS,'formal-v1-'+label)
    services={r['task_alias']:r['source_task'].split('-')[1] for r in rows}
    for service in ('airline','retail'):
        analyses[service]=evaluate(pred,{k:v for k,v in ref.items() if services[k[0]]==service},ARMS,PAIRS,'formal-v1-'+service)
    main=analyses['consensus']['contrasts']['route_evidence_vs_coverage']
    miss=main['miss_reduction'];false=main['extra_false_penalty']
    u={name:uncertainty(z['task_differences'],families,name=='extra_false_penalty') for name,z in main.items()}
    harm=u['extra_false_penalty']['task']
    upper=harm['upper_one_sided95'] if harm['nondegenerate'] else harm.get('zero_discordance_exact_upper_probability')
    gates={'benefit_at_least_five_pp':miss['point'] is not None and miss['point']>=.05,
           'positive_task_interval':u['miss_reduction']['task']['nondegenerate'] and u['miss_reduction']['task']['interval95'][0]>0,
           'false_penalty_point_and_upper_within_two_pp':false['point'] is not None and false['point']<=.02 and upper is not None and upper<=.02}
    changed=[{'task':k[0],'query':k[1],'endpoint':k[2],'reference':ref[k],
              'candidate':pred[k,'route_evidence']['state'],'coverage':pred[k,'coverage']['state']}
             for k in sorted(grid) if pred[k,'coverage']['state']!=pred[k,'route_evidence']['state']]
    save(HERE/'analysis.json',{'analyses':analyses,'primary_uncertainty':u,'numerical_gates':gates,'joint_numeric_pass':all(gates.values()),
        'reference_resolution':dict(Counter(r['resolution'] for r in evidence)),
        'first_two_state_counts':dict(Counter(str([r['reader_states'].get('first'),r['reader_states'].get('second')]) for r in evidence)),
        'reference_states':dict(Counter(ref.values())), 'changed_cells':changed,
        'evidence_limit':'A numeric pass on blind machine readings requires corroborating claim-level source audits for statements about genuine violations. Family-cluster interval is a prespecified dependence sensitivity.',
        'locks':{str(p.relative_to(REPO)):sha(p) for p in [formal/'design.lock.json',HERE/'study/predictions.lock.json',HERE/'reference/study/reference.lock.json']}})
    print('Verified four-arm grid and evaluated all 188 planned positions')

if __name__=='__main__':analyze()
