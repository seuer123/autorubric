"""Compare the sealed source judgments on the three new-observable tasks."""
from collections import Counter
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'pool_source_scope'
EXP=HERE.parents[1]
REPO=EXP.parent
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import check_lock,load,save,sha


def cell(r):
    return r['task'],r['query'],r['endpoint']


def main():
    left=HERE/'analysis.lock.json';right=SOURCE/'delivery.lock.json'
    check_lock(left,REPO);check_lock(right,SOURCE)
    names=load(HERE/'protocol.json')['arms']
    scores={(cell(r),r['arm']):r['state'] for r in load(HERE/'predictions.json')['rows']}
    certs=load(SOURCE/'endpoint_states.json')['rows']
    assert len(certs)==len({cell(x) for x in certs})==12
    r=[]
    for x in certs:
        k=cell(x)
        a={z:scores[k,z] for z in names}
        r.append(dict(task=k[0],query=k[1],endpoint=k[2],source=x['state'],predictions=a))
    counts={}
    for ep in ('C','R','all'):
        env=[x for x in r if ep=='all' or ep==x['endpoint']]
        counts[ep]=dict(known=dict(Counter(str(x['source']) for x in env)),
            missed={a:sum(x['source']=='violated' and x['predictions'][a]!='violated' for x in env) for a in names},
            falsely_flagged={a:sum(x['source'] in ('satisfied','not_applicable') and x['predictions'][a]=='violated'
                                  for x in env) for a in names})
    save(HERE/'source_sensitivity.json',dict(cells=r,counts=counts,
         candidate_changed_on_source_undetermined=sum(x['source'] is None and len(set(x['predictions'].values()))>1 for x in r)))
    paths=[left,right,Path(__file__).resolve(),HERE/'source_sensitivity.json']
    save(HERE/'source_sensitivity.lock.json',{'files':{str(p.relative_to(REPO)):sha(p) for p in paths}})
    print('Sealed source match for the 12 first-opportunity endpoint cells.')


if __name__=='__main__':main()
