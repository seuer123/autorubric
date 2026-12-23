"""Check the predeclared claim against the actual saved reason (human source reading)."""
from pathlib import Path
import argparse,json,hashlib
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
load=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def check():
    table=load(HERE/'comparison.json')
    rrows=[row for row in table['rows'] if row['endpoint']=='R']
    q74=[r for r in rrows if r['source_task']=='tau-retail-74']
    q63=[r for r in rrows if r['source_task']=='tau-retail-63']
    assert len(q74)==len(q63)==2
    for row in q74:
        assert row['state']=='violated' and 'e030' in row['events']
        assert not {'e024','e026'}&set(row['events'])
        assert 'pending' in row['reason'] and ('omitted' in row['reason'] or 'incomplete' in row['reason'])
    for row in q63:
        assert row['state']=='satisfied' and 'e016' not in row['events']
    paths=[]
    for job in load(HERE/'gen_index.json'):
        paths.extend(sorted((EXP/'formal_v1/tool/study/attempts/gen'/job['prior_gen']).glob('*.json')))
    failed=[(p,load(p)) for p in paths if load(p)['status']=='failed']
    assert len(failed)==6 and all(not a['usage'] for _,a in failed)
    assert all(any('workspace routing discovery failed' in note for note in a['transport_notes']) for _,a in failed)
    return {'known_selected_cases':True,'claim_scope_diagnostic':{r['query']+' '+r['arm']:{'targeted_verdict_supported_in_reason':False,'state':r['state'],'reason':r['reason'],'cited':r['events'],'target_source_events':r['reference_event_ids']} for r in rrows},'raw_old_transport_failures':{str(p.relative_to(EXP)):sha(p) for p,_ in failed},'historical_failures_reason':'All six recorded workspace routing discovery failure and had no returned usage. They were not six length/schema rejections.','interpretation':'A score on the endpoint can match a positive reference for a different, scope-sensitive reason. None of the four reasons identifies the preregistered substantive claim. This reason tracing is retrospective.'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--create',action='store_true');args=p.parse_args()
    out=HERE/'witness_audit.json';result=check()
    if args.create:
        with out.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
    assert load(out)==result
    print('Checked four R rationales and six historical routing failures.')
