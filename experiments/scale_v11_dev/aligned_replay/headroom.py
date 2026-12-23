"""Calculate how many known baseline misses are addressable with its existing rubrics."""
from collections import defaultdict
from pathlib import Path
from statistics import mean
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
TOOL=EXP/'formal_v1/tool'
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import check_lock,load,save,sha


def location(r):
    return r['task'],r['query'],r['endpoint']


def main():
    lock=HERE/'analysis.lock.json'
    check_lock(lock,REPO)
    v=load(TOOL/'reference/study/labels.json')['rows']
    p={(location(r),r['arm']):r for r in load(HERE/'predictions.json')['rows']}
    sources=load(TOOL/'reference/source_checks.formal.json')['rows']
    known={location(r):r['witness']['state'] for r in sources if r['witness']}
    ref={location(r):r['state'] for r in v}
    previous={(r['task'],r['query']) for r in load(EXP/'scale_v10_dev/scope_crossover/score_index.json')}
    views={'full':ref,'C':{k:v for k,v in ref.items() if k[2]=='C'},
           'R':{k:v for k,v in ref.items() if k[2]=='R'},
           'outside_prior_crossover':{k:v for k,v in ref.items() if k[:2] not in previous},
           'source_grounded_subset':known}
    matrices={}
    for view,references in views.items():
        base=defaultdict(lambda:[0,0,0])
        missed=[]
        for k,v in references.items():
            if v!='violated':continue
            t=k[0];x=p[k,'coverage']
            estimated=x['state']
            base[t][0]+=1
            base[t][1]+=estimated!='violated'
            base[t][2]+=estimated is not None and estimated!='violated'
            if estimated!='violated':
                a=p[k,'route_evidence']
                missed.append(dict(task=t,query=k[1],endpoint=k[2],prediction=estimated,source=known.get(k),
                                   truly_missing_input=x['score_id'] is None,reason=x['missing_reason'],candidate=a['state']))
        # Fixing every returned baseline miss is an optimistic mathematical bound, not an estimated method.
        ceiling=lambda i:mean(v[i]/v[0] for v in base.values()) if base else None
        matrices[view]=dict(positive_endpoint_count=sum(v[0] for v in base.values()),positive_tasks=len(base),
                            maximum_reduction_if_all_baseline_misses_were_fixed=ceiling(1),
                            maximum_reduction_if_only_returned_baseline_misses_were_fixed=ceiling(2),
                            missed=missed)
    output=HERE/'headroom.json'
    save(output,dict(views=matrices,
                      interpretation='Keep the same tasks and true-positive denominators. Returned-miss ceiling cannot repair absent generations or transport failures; as an upper bound it also ignores any additional false penalties. Bounds for the small source-grounded subset are not applicable to the task population.'))
    paths=[lock,output,TOOL/'reference/source_checks.formal.json',Path(__file__).resolve()]
    save(HERE/'headroom.lock.json',{'files':{str(x.relative_to(REPO)):sha(x) for x in paths}})


if __name__=='__main__':main()
