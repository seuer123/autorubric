"""Compare auditable task-specific predicates with both independent readings and frozen decisions."""
from analysis18 import D,EXP,ARMS,PAIRS
from compare import load,save,sha,check_lock,prediction,evaluate,grid
def main():
    ev,_=grid(D/'scoring')
    pred=prediction(D/'study',ev,ARMS)
    labels={(r['task'],r['query'],r['endpoint']):r for r in load(D/'joined.json')}
    p=D/'trace_checks/cells.json'
    checked=load(p)['cells']
    assert len(checked)==len(labels)==72
    all_cells={(c['task_id'],c['trajectory_id'],c['endpoint']):c for c in checked}
    assert set(all_cells)==set(labels)
    fixed={k:r['state'] for k,r in all_cells.items() if r['state'] is not None}
    assert all(v in ('violated','not_applicable','satisfied','unknown') for v in fixed.values())
    concordant=[];discordant=[]
    for k,v in fixed.items():
        primary=labels[k]['primary'];repeat=labels[k]['repeat']
        (concordant if v==primary==repeat else discordant).append({'task':k[0],'query':k[1],'endpoint':k[2],
                                                                    'predicate':v,'primary':primary,'repeat':repeat})
    sub={}
    for a in ('all','C','R'):
        z={k:v for k,v in fixed.items() if a=='all' or k[2]==a}
        if z:sub[a]=evaluate(pred,z,ARMS,PAIRS,'trace-predicate18'+a)
    save(D/'check_comparison.json',{'whole_endpoint_cells':len(fixed),'all_cells':72,'both_references_match':len(concordant),
        'predicate_disagreements':discordant,'independent_subsets':sub,'inputs':{str(f.relative_to(D)):sha(f) for f in [
            p,D/'study/predictions.lock.json',D/'joined.json']},'interpretation':'Case predicates supply a determinate subset where the checked evidence carries a whole endpoint. Unchecked or partial cases are not negatives. Predicates include investigator interpretation of natural language and only provide their stated scope.'})
if __name__=='__main__':main()
