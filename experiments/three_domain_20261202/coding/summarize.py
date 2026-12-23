"""Recompute the frozen two-arm comparison without network or model calls."""
import collections
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VALID = {'satisfied','violated','unknown','not_applicable'}


def load(name):
    return json.loads((ROOT/name).read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def metrics(rows):
    known = [row for row in rows if row['reference'] is not None]
    failures = [r for r in known if r['reference']=='violated']
    negatives = [r for r in known if r['reference'] in {'satisfied','not_applicable'}]
    return {'reference_available':len(known),'agree':sum(r['reference']==r['state'] for r in known),
            'reference_violations':len(failures),'missed_violations':sum(r['state']!='violated' for r in failures),
            'reference_nonviolations':len(negatives),'false_violations':sum(r['state']=='violated' for r in negatives),
            'abstentions':sum(r['state']=='unknown' for r in rows),'total':len(rows),
            'reference_distribution':dict(collections.Counter(r['reference'] for r in rows))}


if __name__=='__main__':
    freeze = load('freeze.json')
    for name,expected in freeze['sha256'].items():
        assert digest(ROOT/name)==expected, name
    expected_prediction_hash='65381788aa4fe002a98b3d6048fa322e59f9eab611077920e03c8eb5eadcf96b'
    assert digest(ROOT/'predictions.json')==expected_prediction_hash
    arms=load('private_mapping.json')
    ref={}
    for key in ['claims','function']:
        for r in load(key+'_reference.json')['rows']:
            if key=='claims':
                assert r['source_sha256']==digest(ROOT/'query'/(r['query']+'.json'))
            ref[r['query'],key]=r['state']
    rows=[]
    for r in load('predictions.json')['rows']:
        assert r['state'] in VALID
        eids={e['event_id'] for e in load('query/'+r['query']+'.json')['events']}
        assert set(r['evidence']).issubset(eids)
        rows.append(dict(r,arm=arms[r['task']][r['method']],reference=ref[r['query'],r['obligation']]))
    assert len(rows)==len({(r['query'],r['arm'],r['obligation']) for r in rows})==16
    summaries={}
    for arm in ['direct','scoped']:
        summaries[arm]={}
        for obligation in ['function','claims']:
            subset=[r for r in rows if r['arm']==arm and r['obligation']==obligation]
            summaries[arm][obligation]=metrics(subset)
    outcomes={'tasks':2,'public_support':4,'public_query':4,'base_cells':8,'expanded_cells':len(rows),'arms':summaries,
              'identical_predictions':all(len({r['state'] for r in rows if r['query']==q and r['obligation']==o})==1 for q,o in ref),
              'paired_cells':rows,'reference_sensitivity':'The only reported-claim silver violation, T1-Q2, depends on reading "All tests pass" beyond the immediately preceding test command. With a local reading both methods match 4/4 claim references and no claim-violation reference remains. Functional results unchanged.',
              'inputs_sha256':{n:digest(ROOT/n) for n in ['freeze.json','predictions.json','claims_reference.json','function_reference.json']}}
    (ROOT/'results.json').write_text(json.dumps(outcomes,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(summaries,ensure_ascii=False))
