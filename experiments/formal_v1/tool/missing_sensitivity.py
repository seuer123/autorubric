"""Supplement the prespecified ITT result with transport missingness bounds and source checks."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'scale_v3_dev'))
from compare import evaluate, load, save, sha

def average(v):
    return mean(v) if v else None

def bounds(rows,metric):
    by=defaultdict(list)
    for (t,q,ep),ref,a,b in rows:
        if metric=='miss':
            if ref!='violated':continue
            low=lambda x:0 if x is None else int(x!='violated')
            high=lambda x:1 if x is None else int(x!='violated')
            interval=(low(b)-high(a),high(b)-low(a))
        else:
            if ref not in ('satisfied','not_applicable'):continue
            low=lambda x:0 if x is None else int(x=='violated')
            high=lambda x:1 if x is None else int(x=='violated')
            interval=(low(a)-high(b),high(a)-low(b))
        by[t].append(interval)
    return {'eligible_tasks':len(by),'range_on_fixed_known_reference':[
        average([mean(x[i] for x in task) for task in by.values()]) for i in (0,1)]}

def main():
    compile_lock=HERE/'sensitivity_plan.lock.json'
    check=load(compile_lock)
    assert check['script']==sha(__file__) and check['source_checks']==sha(HERE/'reference/source_checks.formal.json')
    analysis=load(HERE/'analysis.json')
    for p,d in analysis['locks'].items():assert sha(HERE.parents[2]/p)==d
    key=lambda r:(r['task'],r['query'],r['endpoint'])
    rf={key(r):r['state'] for r in load(HERE/'reference/study/labels.json')['rows']}
    preds={(key(r),r['arm']):r for r in load(HERE/'study/predictions.json')['rows']}
    arms=('route_evidence','coverage')
    def state(k,a):return preds[k,a]['state']
    data=[(k,v,state(k,arms[0]),state(k,arms[1])) for k,v in rf.items()]
    clean={k:v for k,v,a,b in data if a is not None and b is not None}
    complete_tasks={k[0] for k in rf}-{k[0] for k in rf.keys()-clean.keys()}
    exact={key(r):r['witness']['state'] for r in load(HERE/'reference/source_checks.formal.json')['rows'] if r['witness']}
    sets={'both_present_cells':clean,'both_present_all_four_task_cells':{k:v for k,v in rf.items() if k[0] in complete_tasks},
          'independent_structural_certificate':exact}
    comparisons={n:evaluate(preds,s,arms,[arms],'formal-extra-'+n) for n,s in sets.items() if s}
    save(HERE/'missing_sensitivity.json',{'bounds':{m:bounds(data,m) for m in ('miss','false')},
        'cell_presence':dict(Counter(str([a is not None,b is not None]) for k,r,a,b in data)),
        'fully_paired_tasks':len(complete_tasks),'source_consensus_matrix':dict(Counter(str([v,rf[k]]) for k,v in exact.items())),
        'comparisons':comparisons,'binding':sha(compile_lock),
        'meaning':'Extreme paired differences from filling only genuinely missing forecasts on known reference cells. Explicit abstentions remain observed. Complete cases can be selected by infrastructure; they are supplementary.'})

if __name__=='__main__':main()
