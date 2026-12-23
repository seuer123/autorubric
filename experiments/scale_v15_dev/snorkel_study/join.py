from audit import run as execution
from support_case import run as support_case
from run import *
def main():
    verify('predictions.lock.json');execution();support_case()
    rp=HERE/'reference';rl=rp/'reference.lock.json'
    assert sha(rl)=='0802bb003e60fd1950ebba7039ea59d396d260135695c6b23fbfc034bea8b6bd'
    for n,h in load(rl)['files'].items():assert sha(rp/n)==h
    labs={(r['query'],r['endpoint']):r for r in load(rp/'labels.json')['rows']}
    assert len(labs)==4
    rows=load(HERE/'predictions.json')['rows'];joined=[]
    for r in rows:
        ref=labs[r['query'],r['endpoint']];assert r['task']==ref['task']
        joined.append({**r,'reference_state':ref['state'],'reference_evidence':ref['evidence']})
    metrics={}
    for a in ARMS:
        rr=[r for r in joined if r['arm']==a];det=[r for r in rr if r['reference_state'] in ('satisfied','violated','not_applicable')]
        uncertain=[r for r in rr if r['reference_state']=='unknown']
        metrics[a]={'known_cells':len(det),'known_correct':sum(r['state']==r['reference_state'] for r in det),
                    'known_violations':sum(r['reference_state']=='violated' for r in det),'known_false_penalties':sum(r['state']=='violated' and r['reference_state']!='violated' for r in det),
                    'unknown_reference':len(uncertain),'states_on_unknown_reference':[r['state'] for r in uncertain],
                    'if_initial_299_is_future_proposal':{'known_correct':sum(r['state']==r['reference_state'] for r in det)+sum(r['state']=='satisfied' for r in uncertain),'out_of':len(rr),'false_penalties':sum(r['state']=='violated' for r in uncertain),'abstentions':sum(r['state']=='unknown' for r in uncertain)}}
    save(HERE/'comparison.json',{'reference_lock_sha256':sha(rl),'prediction_lock_sha256':sha(HERE/'predictions.lock.json'),'counts':metrics,'rows':joined,'boundary':'The reference reader received Support progress summaries, not raw Support or predictions during label freeze. Same person later knew both. Unknown reference is a genuine uncertainty; never count the generic penalty as an established false positive, or candidate abstention as an extra verified win. No source-confirmed violation among three determinate cells.'})
    lock('delivery.lock.json',[HERE/n for n in ('README.md','join.py','audit.py','execution_audit.json','support_case.py','support_case.json','comparison.json','support.lock.json','design.lock.json','generation.lock.json','predictions.lock.json','reference/reference.lock.json')])
    verify('delivery.lock.json');print(sha(HERE/'delivery.lock.json'))
if __name__=='__main__':main()
