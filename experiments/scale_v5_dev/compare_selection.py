"""Measure the selected pair alone against the generic-generator development controls."""
from collections import Counter
from pathlib import Path
from statistics import mean
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parent
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import check_lock, evaluate, grid, load, prediction, save, sha

def main():
    old=EXP/'scale_v3_dev/next_cohort'
    new=HERE/'selection'
    arms=('coverage','random','grounded_direct','grounded_ledger')
    arm='intent_route_pair'
    events,_=grid(old/'scoring')
    prior=prediction(old/'study',events,arms)
    after=prediction(new,events,[arm])
    refs={(r['task'],r['query'],r['endpoint']):r['primary'] for r in load(old/'joined.json')}
    checks=load(old/'check_comparison.json')
    assert sha(old/'trace_checks/cells.json')==checks['inputs']['trace_checks/cells.json']
    direct={(r['task_id'],r['trajectory_id'],r['endpoint']):r['state'] for r in load(old/'trace_checks/cells.json')['cells'] if r['state'] is not None}
    assert len(refs)==72 and len(direct)==45
    pairs=[(arm,a) for a in arms]
    selected=load(new/'selection.json')
    changed={r['task'] for r in selected['rows'] if 'coverage' not in r['matches_historical_arms']}
    full={**prior,**after}
    stats={}
    for name,group in [('all',refs),('direct_evidence',direct),('changed_vs_coverage',{k:v for k,v in refs.items() if k[0] in changed})]:
        stats[name]=evaluate(full,group,(*arms,arm),pairs,'route-selection-'+name)
    for k in refs:
        if k[0] not in changed:assert after[k,arm]['score_id']==prior[k,'coverage']['score_id']
    changes=[{'task':t,'query':q,'endpoint':ep,'baseline':prior[(t,q,ep),'coverage']['state'],
              'candidate':after[(t,q,ep),arm]['state'],'reference':v,'direct_reference':direct.get((t,q,ep))}
             for (t,q,ep),v in refs.items() if prior[(t,q,ep),'coverage']['state']!=after[(t,q,ep),arm]['state']]
    check_lock(new/'delivery.lock.json',EXP.parent)
    save(HERE/'selection_comparison.json',{'comparisons':stats,'changes':changes,'selected_pair_audit':selected['summary'],
        'witness_status':load(new/'witness_audit.json')['summary'],'inputs':{str(p.relative_to(EXP)):sha(p) for p in [
            old/'joined.json',old/'study/predictions.lock.json',new/'delivery.lock.json',new/'selection.lock.json',
            new/'predictions.lock.json',new/'witness_audit.json',Path(__file__)]}})
    for a,s in stats['all']['arms'].items():
        info=s['counts']
        print(a,info['misses'],info['positives'],info['false_penalties'],info['nonviolations'])
    c=stats['all']['contrasts'][arm+'_vs_coverage']
    print([(k,v['point'],v['interval95']) for k,v in c.items()])

if __name__=='__main__':main()
