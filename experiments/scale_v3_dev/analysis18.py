"""Report the independent 18-task development replication with fixed task and family analyses."""
import argparse
from collections import Counter,defaultdict
import hashlib
from pathlib import Path
import random
from statistics import mean
import compare
from compare import BASE,EXP,grid,prediction,evaluate,check_lock,load,save,sha
from paired_analysis import rates,percent_rank
D=BASE/'next_cohort'
ARMS=('random','coverage','grounded_direct','grounded_ledger')
PAIRS=[('grounded_ledger','coverage'),('grounded_direct','coverage'),('grounded_ledger','grounded_direct'),('grounded_ledger','random')]

def family_interval(group,split):
    c=group['arms']
    out={}
    for metric,sign in [('miss_rate',-1),('false_penalty_rate',1)]:
        by=defaultdict(list)
        for t,f in split.items():
            left=rates(c['grounded_ledger']['by_task'][t])[metric];right=rates(c['coverage']['by_task'][t])[metric]
            if left is not None and right is not None:by[f].append(sign*(left-right))
            else:by[f]
        fam=list(sorted(by));rng=random.Random('fixed-eighteen-cluster-'+metric);values=[]
        for _ in range(5000):
            task_differences=[v for f in rng.choices(fam,k=len(fam)) for v in by[f]]
            if task_differences:values.append(mean(task_differences))
        values.sort()
        out[metric]={'task_weighted_cluster_bootstrap_interval95':[percent_rank(values,.025),percent_rank(values,.975)] if values else None,
            'families_with_denominator':sum(bool(ns) for ns in by.values()),'families_in_cohort':len(fam),'nonempty_resamples':len(values),
            'family_equal_weighted_point':mean([mean(ns) for ns in by.values() if ns]) if any(by.values()) else None,
            'degenerate_empirical_interval':bool(values) and values[0]==values[-1]}
    return out
def plan():
    save(D/'analysis_plan.json',{'script_sha256':sha(__file__),'analysis_core_sha256':sha(compare.__file__),
        'split_sha256':sha(D/'split.lock.json'),'materials_sha256':sha(D/'materials.lock.json'),
        'primary':'All 18 fixed tasks, task-level paired C/R primary with preregistered independent model readings; unknown or missing versus violation is a miss. Four arms, coverage baseline; secondary arm comparisons retained even if outcomes unfavorable. No pooling with the six discovery tasks.',
        'uncertainty':'Percentile task bootstrap; used-family-cluster resampling with task weighting and family-equal point as sensitivity. Exploratory clusters observed in development previously, not cross-family generalization.',
        'stability':'Include all positions with missing states and by-endpoint counts. Separate second reader and agreement-only. No model selection from this evaluation or retrospective deletion of repeat-family samples.'})
def analyze():
    assert sha(__file__)==load(D/'analysis_plan.json')['script_sha256']
    check_lock(D/'materials.lock.json',D)
    for name in ('design','generation','evaluation_inputs','predictions'):check_lock(D/'study'/(name+'.lock.json'),EXP.parent)
    ev,po=grid(D/'scoring')
    assert len(ev)==72 and len({k[0] for k in ev})==18
    pred=prediction(D/'study',ev,ARMS)
    compare.FRESH=D
    refs={name:compare.fresh_ref(name,ev,po) for name in ('primary','repeat')}
    refs['agreement_only']={k:r if refs['repeat'][k]==r else 'unknown' for k,r in refs['primary'].items()}
    summary={}
    for name,z in refs.items():
        summary[name]={s:evaluate(pred,{k:v for k,v in z.items() if s=='all' or k[2]==s},ARMS,PAIRS,'cohort18'+name+s) for s in ('all','C','R')}
    rows=[{'task':k[0],'query':k[1],'endpoint':k[2],'primary':refs['primary'][k],'repeat':refs['repeat'][k],
        'methods':{a:{'state':pred[k,a]['state'],'reason':pred[k,a]['reason'],'source_event_ids':pred[k,a]['source_event_ids']} for a in ARMS}} for k in sorted(ev)]
    save(D/'joined.json',rows)
    fam={r['task_id']:r['family_id'] for r in load(D/'split.lock.json')['selection']}
    assert set(fam)=={k[0] for k in ev}
    save(D/'analysis.json',{'summary':summary,'method_family_sensitivity':{s:family_interval(z['all'],fam) for s,z in summary.items()},
        'reader_agreement':{ep:sum(refs['primary'][k]==refs['repeat'][k] for k in ev if k[2]==ep) for ep in ('C','R')},
        'bindings':{str(p.relative_to(D)):sha(p) for p in [D/'study/predictions.lock.json',D/'joined.json',D/'reference/primary/labels.json',D/'reference/repeat/labels.json',D/'analysis_plan.json']}})
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('phase',choices=['plan','analyze']);(plan if a.parse_args().phase=='plan' else analyze)()
