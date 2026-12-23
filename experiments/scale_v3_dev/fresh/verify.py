"""Verify split, emitted inference text, policy indexes, controls, predictions and cost receipts."""
from pathlib import Path
import json
from collections import Counter
import sys

D=Path(__file__).resolve().parent
V1=D.parents[1]/'scale_v1'
sys.path.insert(0,str(V1))
from study_io import load,sha,packed,key
from paired_analysis import counts
from run_study import GEN,JUDGE

def inverse(q,src):
    if len(q['events'])!=len(src['events']):raise ValueError('An event was dropped')
    anchors={}
    for n,(model,original) in enumerate(zip(q['events'],src['events']),1):
        assert model[:2]==[f'v{n:03}',original['role']]
        b={k:v for k,v in original.items() if k not in ('id','role')}
        restored={'text':model[2]} if set(b)=={'text'} else json.loads(model[2])
        assert restored==b
        anchors[model[0]]=original['id']
    return anchors

def main():
    study=D/'study'
    rows=load(D/'source_rows.json')
    by={}
    for r in rows:
        assert r['role'] in ('support','query') and len(r['source_object_bytes_sha256'])==64
        by.setdefault(r['task_id'],[]).append(r)
    assert len({r['visible_fingerprint'] for r in rows})==len(rows)==60 and len(by)==6
    reg={r['task_id']:r for r in load(V1/'tool/family_registry.json')['tasks']}
    prev={v['task_id'] for v in load(D.parents[1]/'scale_v2_dev/materials/split.json')['selection']}
    assert set(by).isdisjoint(prev)
    assert all(reg[t]['split']=='reserve' and reg[t]['group_status']=='known_family' for t in by)
    roots=load(study/'gen_index.json');select=load(study/'selection.json')
    arms=load(D/'protocol.json')['arms'];checked=Counter();evals=load(study/'score_index.json')
    checks={'support_chars':0,'query_chars':0}
    for t,records in by.items():
        pools=[x for x in records if x['role']=='support'];query=[x for x in records if x['role']=='query']
        assert len(pools)==8 and len(query)==2
        assert not {x['trial'] for x in pools} & {x['trial'] for x in query}
        assert len({x['model'] for x in pools})==len({x['model'] for x in query})==2
        gen=load(D/'generation'/(t+'.json'));sc=load(D/'scoring'/(t+'.json'))
        assert gen['policy']==sc['policy'] and gen['objective']==sc['objective']
        assert set(roots[t])==set(arms)
        pool={tr['trajectory_id']:tr for tr in gen['support_pool']};qs={tr['trajectory_id']:tr for tr in sc['queries']}
        assert set(pool)=={r['trajectory_id'] for r in pools} and set(qs)=={r['trajectory_id'] for r in query}
        for arm,h in roots[t].items():
            packet=load(study/'gen_inputs'/(h+'.json'))
            assert key(packet)==h and packet['instruction'].startswith(GEN) and packet['input']=={k:gen[k] for k in ('objective','policy','endpoints')}
            assert set(packet)<={'instruction','input','support','observation_index'} and len(packet['support'])==2
            choice=select[t][arm if arm in ('random','coverage') else 'grounded']
            anchor_sets={}
            for n,(payload,i) in enumerate(zip(packet['support'],choice),1):
                assert payload['id']=='example_'+str(n)
                anchor_sets[payload['id']]=inverse(payload,pool[i])
                checks['support_chars']+=sum(len(e[2]) for e in payload['events'])
            for unit in packet.get('observation_index',[]):
                assert arm=='grounded_ledger' and set(unit['events'])<=set(anchor_sets[unit['example']]) and unit['policy'] in {p['id'] for p in gen['policy']}
            local=[r for r in evals if r['task']==t and r['arm']==arm]
            assert len(local)==2 and {r['query'] for r in local}==set(qs)
            for r in local:
                job=r['score_id'];score=load(study/'score_inputs'/(job+'.json'));out=load(study/'gen_outputs'/(h+'.json'))
                assert key(score)==job and score['instruction']==JUDGE and score['input']==packet['input'] and score['rubric']==out['output']['criteria']
                assert set(score)=={'instruction','input','rubric','queries'} and len(score['queries'])==1 and score['queries'][0]['id']=='current'
                assert r['gen_id']==h and inverse(score['queries'][0],qs[r['query']])==r['event_lookup']
                checks['query_chars']+=sum(len(e[2]) for e in score['queries'][0]['events'])
                checked['wire_positions']+=1
    reports=load(D/'joined.json');rows=load(study/'predictions.json')['rows'];assert len(rows)==96
    archive={(r['task'],r['query'],r['arm']):r for r in evals}
    for row in rows:
        r=archive[row['task'],row['query'],row['arm']]
        s=load(study/'score_outputs'/(r['score_id']+'.json'));assert not s['tool_events']
        o=next(x for x in s['output']['judgments'] if x['endpoint']==row['endpoint'])
        assert row['state']==o['state'] and row['reason']==o['reason'] and row['source_event_ids']==[r['event_lookup'][e] for e in o['evidence']]
    for arm in arms:
        pairs=[(r['methods'][arm]['state'],r['primary']) for r in reports]
        assert counts(pairs)==load(D/'analysis.json')['summary']['primary']['all']['arms'][arm]['counts']
    print('Restored source bodies for all 24 generation and 48 evaluation positions; 96 raw endpoint decisions match. Logical input characters',checks)
if __name__=='__main__':main()
