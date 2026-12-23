"""Describe independent re-scoring runs without treating repeated grades as extra tasks."""
from collections import Counter
from itertools import combinations
from compare import BASE,FRESH,EXP,check_lock,load,save,sha,evaluate,grid

ROOT=FRESH/'repeat_score'
ARMS=('coverage','grounded_ledger')
def main():
    check_lock(ROOT/'predictions.lock.json',EXP.parent)
    for n in (1,2):check_lock(ROOT/f'round_{n}/predictions.lock.json',EXP.parent)
    obs=load(ROOT/'predictions.json')
    prior=[dict(r,replicate=0) for r in load(FRESH/'study/predictions.json')['rows'] if r['arm'] in ARMS]
    rows=prior+obs['rows']+[dict(r,state=None,source_event_ids=[]) for r in obs['missing']]
    ev,_=grid(FRESH/'scoring')
    pred={n:{} for n in (0,1,2)}
    for r in rows:
        k=(r['task'],r['query'],r['endpoint']);a=r['arm'];n=r['replicate']
        assert set(r['source_event_ids'])<=ev[k] and (k,a) not in pred[n]
        pred[n][k,a]=r
    assert all(set(x)=={(k,a) for k in ev for a in ARMS} for x in pred.values())
    labels=load(FRESH/'joined.json');scope={}
    for name in ('primary','repeat'):
        z={(r['task'],r['query'],r['endpoint']):r[name] for r in labels}
        scope[name]={str(n):evaluate(p,z,ARMS,[('grounded_ledger','coverage')],'repeat_'+name+str(n)) for n,p in pred.items()}
    spread={}
    for a in ARMS:
        spread[a]=[dict(task=k[0],query=k[1],endpoint=k[2],states=[p[k,a]['state'] for p in pred.values()]) for k in sorted(ev)
                   if len({p[k,a]['state'] for p in pred.values()})>1]
    case=('tau-retail-57','Q-bcebd8652','R')
    observed={a:[p[case,a]['state'] for p in pred.values()] for a in ARMS}
    save(ROOT/'robustness.json',{'rounds':[0,1,2],'scopes':scope,'changed_across_ratings':spread,'original_discordant_case':observed,
        'original_prediction_lock':sha(FRESH/'study/predictions.lock.json'),'new_prediction_lock':sha(ROOT/'predictions.lock.json'),
        'analysis_contract':'Separate counts, paired task effects and switches per round. These are repeated grades of the same 12 executions of 6 tasks under 2 frozen methods. No cross-round pooling or multiplicity claim.'})
if __name__=='__main__':main()
