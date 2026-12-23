"""Reconstruct the condition pair and validate sealed outputs without inference."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
STUDY=EXP/'formal_v1/tool/study'
sys.path.insert(0,str(EXP/'scale_v1'))
from study_io import load,key,save


def verify():
    def locked(path):
        x=load(path)['files']
        for name,old in x.items():
            assert sha256((REPO/name).read_bytes()).hexdigest()==old, name
    for s in ('method','evaluation_inputs','predictions','analysis'):
        locked(HERE/(s+'.lock.json'))
    actual=load(HERE/'predictions.json')['rows']
    rows={(r['task'],r['query'],r['arm'],r['endpoint']):r for r in actual}
    index=load(HERE/'score_index.json')
    assert len(rows)==len(actual)==4*len(index)
    fresh=Counter();diff=Counter();wire=Counter()
    for slot in index:
        ids=slot['conditions']
        original=slot['original_score_id']
        assert original==ids['legacy_replay']
        task,query=slot['task'],slot['query']
        if not original:
            assert not any(ids.values())
            assert all(rows[task,query,a,ep]['state'] is None for a in ids for ep in ('C','R'))
            continue
        p1=(HERE/'score_inputs'/(original+'.json')).read_bytes()
        p0=(STUDY/'score_inputs'/(original+'.json')).read_bytes()
        assert p1==p0
        a=json.loads(p1);b=load(HERE/'score_inputs'/(ids['aligned_R']+'.json'))
        assert len(a['queries'])==1 and a['queries']==b['queries'] and a['rubric']==b['rubric']
        end=b['input']['endpoints']
        assert end['C']==a['input']['endpoints']['C'] and end['R'].startswith(a['input']['endpoints']['R']+' ')
        assert key(a)==original and key(b)==ids['aligned_R']
        assert {**b,'input':{**b['input'],'endpoints':a['input']['endpoints']}}==a
        for arm,h in ids.items():
            attempt_files=list((HERE/'attempts/score'/h).glob('*.json'))
            for path in attempt_files:
                v=load(path)
                fresh['attempts']+=1
                fresh['failures']+=v['status']!='ok'
                fresh['unknown_usage']+=not v.get('usage')
                wire.update(v.get('usage',{}))
            receipt=HERE/'score_outputs'/(h+'.json')
            if not receipt.exists():
                assert all(rows[task,query,arm,ep]['state'] is None for ep in ('C','R'))
                continue
            assert [x.stem for x in attempt_files]
            d=load(receipt)
            assert d['packet_sha256']==h and not d['tool_events']
            parsed=json.loads(re.sub(r'^`{3}(?:json)?s*|s*`{3}$','',d['raw'].strip()))
            assert parsed==d['output'] and len(parsed['judgments'])==2
            for r in parsed['judgments']:
                v=rows[task,query,arm,r['endpoint']]
                assert r['state']==v['state'] and r['reason']==v['reason']
                assert v['source_event_ids']==[slot['event_lookup'][tag] for tag in r['evidence']]
                fresh['valid_forecasts']+=1
        for ep in ('C','R'):
            l,u=(rows[task,query,arm,ep]['state'] for arm in ids)
            diff[ep+' exact state agreement']+=l==u
            diff[ep+' both returned']+=l is not None and u is not None
    cost=load(HERE/'costs.json')['physical_union']
    assert fresh['attempts']==cost['counts'].get('attempts',0)
    assert fresh['failures']==cost['counts'].get('failures',0)
    assert fresh['unknown_usage']==cost['counts'].get('no_usage',0)
    assert dict(wire)==cost['usage']
    out=dict(paired_queries=sum(r['original_score_id'] is not None for r in index), planned_query_pairs=len(index),
             full_forecast_grid=len(rows),raw_attempts=dict(fresh),raw_usage=dict(wire), paired_agreements=dict(diff))
    save(HERE/'independent_rebuild.json',out)
    print(out)


if __name__=='__main__':verify()
