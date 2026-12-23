"""Independently reconstruct the complete text at every stored model position from source events."""
from pathlib import Path
import sys
from collections import Counter
from compare import BASE,EXP,load,sha,check_lock
from study_io import key,packed
from run_study import JUDGE,GEN
sys.path.insert(0,str(BASE/'fresh'))
from verify import inverse

D=BASE/'next_cohort'
S=D/'study'
def main():
    check_lock(D/'materials.lock.json',D)
    sel=load(S/'selection.json')
    external={x['task_id']:x for x in load(BASE/'selection_prospective18/selected_pairs.json')['rows']}
    r=load(D/'source_rows.json')
    assert len(r)==len({x['visible_fingerprint'] for x in r})==180
    idx=load(S/'gen_index.json');sc=load(S/'score_index.json')
    assert len(idx)==18 and len(sc)==144
    preds={(r['task'],r['query'],r['endpoint'],r['arm']):r for r in load(S/'predictions.json')['rows']}
    assert len(preds)==288
    summary=Counter()
    for t,arms in idx.items():
        g=load(D/'generation'/(t+'.json'));qfile=load(D/'scoring'/(t+'.json'))
        spec={k:g[k] for k in ('objective','policy','endpoints')};assert spec=={k:qfile[k] for k in spec}
        support={tr['trajectory_id']:tr for tr in g['support_pool']};q={x['trajectory_id']:x for x in qfile['queries']}
        assert len(support)==8 and len(q)==2
        ident=[x for x in r if x['task_id']==t]
        assert len(ident)==10 and len({x['opaque_source_scenario_sha256'] for x in ident})==1
        assert {x['trial'] for x in ident if x['role']=='support'}.isdisjoint(x['trial'] for x in ident if x['role']=='query')
        assert sel[t]['coverage']==external[t]['coverage_pair'] and sel[t]['grounded']==external[t]['grounded_pair']
        for arm,h in arms.items():
            pp=S/'gen_inputs'/(h+'.json')
            if pp.exists():
                pkt=load(pp);assert key(pkt)==h and pkt['instruction'].startswith(GEN) and pkt['input']==spec
                choice=sel[t][arm if arm in ('coverage','random') else 'grounded']
                assert len(pkt['support'])==2
                for i,(inp,j) in enumerate(zip(pkt['support'],choice),1):
                    assert inp['id']==f'example_{i}';inverse(inp,support[j])
                summary['full_generation_positions']+=1
            else:assert load(S/'preflight/gen'/(h+'.json'))['status']=='oversize'
            positions=[x for x in sc if x['task']==t and x['arm']==arm];assert {x['query'] for x in positions}==set(q)
            for pos in positions:
                sid=pos['score_id'];sp=S/'score_inputs'/(str(sid)+'.json')
                if sp.exists():
                    pkt=load(sp);assert pkt['instruction']==JUDGE and key(pkt)==sid and pkt['input']==spec and len(pkt['queries'])==1
                    assert pkt['rubric']==load(S/'gen_outputs'/(h+'.json'))['output']['criteria']
                    assert inverse(pkt['queries'][0],q[pos['query']])==pos['event_lookup']
                    summary['full_score_positions']+=1
                for ep in ('C','R'):
                    p=preds[t,pos['query'],ep,arm]
                    if p['state'] is None:
                        assert p['missing_reason'];summary['missing']+=1;continue
                    assert sp.exists();receipt=load(S/'score_outputs'/(sid+'.json'))
                    result=next(x for x in receipt['output']['judgments'] if x['endpoint']==ep)
                    assert not receipt['tool_events'] and receipt['packet_sha256']==sid
                    assert p['gen_id']==h and p['score_id']==sid and p['state']==result['state'] and p['reason']==result['reason']
                    assert p['source_event_ids']==[pos['event_lookup'][e] for e in result['evidence']]
                    summary['verified_endpoint_predictions']+=1
    return dict(summary)
if __name__=='__main__':print(main())
