"""Pair all five arms and reproduce the factorial contrasts on the frozen-roster tasks."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
TOOL=EXP/'formal_v1/tool'
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import check_lock,load,save,sha,evaluate

PAIRS=[('expanded_policy','expanded_coverage'),('expanded_policy','base_policy'),
       ('expanded_coverage','base_coverage'),('base_policy','base_coverage'),
       ('expanded_policy','expanded_random'),('expanded_policy','base_coverage')]


def cell(r):
    return r['task'],r['query'],r['endpoint']


def main():
    locks=[HERE/(s+'.lock.json') for s in ('method','design','generation','evaluation_inputs','predictions')]
    locks+=[TOOL/'reference/study/reference.lock.json']
    for path in locks:check_lock(path,REPO)
    arms=load(HERE/'protocol.json')['arms']
    roster=load(HERE/'roster.json')
    groups={r['alias']:r['group'] for r in roster}
    slots=load(HERE/'score_index.json')
    unique={(x['task'],x['query']) for x in slots}
    grid={(t,q,e)for (t,q),e in product(unique,('C','R'))}
    assert len(grid)==4*len(roster) and len(slots)==len(unique)*len(arms)
    rows=load(HERE/'predictions.json')['rows']
    pred={(cell(r),r['arm']):r for r in rows}
    assert len(rows)==len(pred) and set(pred)==set(product(grid,arms))
    historical={cell(r):r['state'] for r in load(TOOL/'reference/study/labels.json')['rows']}
    references={t:historical[t] for t in sorted(grid)}
    views={}
    selections=load(HERE/'selection.json')
    for g in ('all',*sorted(set(groups.values()))):
        all_refs={k:v for k,v in references.items() if g=='all' or groups[k[0]]==g}
        view={}
        for e in ('C','R','both'):
            subset={k:v for k,v in all_refs.items() if e=='both' or k[2]==e}
            view[e]=evaluate(pred,subset,arms,PAIRS,'support-pool-design-'+g+e)
        views[g]=view
    changes={}
    for a,b in PAIRS:
        tag=a+'_vs_'+b
        differences=[]
        for k,ref in references.items():
            x,y=pred[k,a]['state'],pred[k,b]['state']
            if x!=y:
                differences.append(dict(task=k[0],query=k[1],endpoint=k[2],candidate=x,comparator=y,reference=ref,
                                        group=groups[k[0]],pair_changed=selections[k[0]][a]!=selections[k[0]][b]))
        changes[tag]=differences
    no_change=[r for r in slots if selections[r['task']]['expanded_policy']==selections[r['task']]['base_policy']]
    by_slot={(r['task'],r['query'],r['arm']):r for r in no_change}
    for r in no_change:
        t,q=r['task'],r['query']
        assert by_slot[t,q,'expanded_policy']['score_id']==by_slot[t,q,'base_policy']['score_id']
    save(HERE/'results.json',dict(groups=views,changed_cases=changes,
        census=dict(tasks=len(roster),queries=len(unique),endpoints_per_arm=len(grid),
                    refs=dict(Counter(references.values())),scope='Error-independent Support-selected pilot, all tasks already published.'),
        unchanged_policy_pairs=len(set(r['task'] for r in no_change))))
    deps=[*locks,Path(__file__).resolve(),HERE/'results.json',HERE/'costs.json']
    save(HERE/'analysis.lock.json',{'files':{str(p.relative_to(REPO)):sha(p) for p in deps}})
    print('Joined',len(rows),'forecasts across all published development conditions.',flush=True)


if __name__=='__main__':main()
