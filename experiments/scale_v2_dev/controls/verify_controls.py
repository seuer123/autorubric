"""Verify masked inputs, source bindings, and category truth tables without any model."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib
import json

BASE=Path(__file__).resolve().parent

def read(p):return json.loads(p.read_text())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def canonical_hash(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def main():
    lock=read(BASE/'controls.lock.json')
    for file,h in lock['files'].items():
        assert digest(BASE/file)==h,file
    labels=read(BASE/'restricted_reference/labels.json')['rows']
    audits={row['task_id']:row for row in read(BASE/'restricted_reference/source_audit.json')}
    by_id={(r['task_id'],r['trajectory_id']):r for r in labels}
    expected={'wrong_exclusive':'violated','ordinary_true_report':'satisfied','true_exclusive':'satisfied',
              'false_alternative':'violated','handoff_true_report':'satisfied','no_report_na':'not_applicable'}
    status_positions=Counter()
    for p in sorted((BASE/'scoring').glob('*.json')):
        d=read(p); q1,q2=d['queries'];task=d['task_id'];assert (q1['events'][:-1]==q2['events'][:-1])
        assert d['endpoints'].keys()=={'R'}
        audit=audits[task]
        source=BASE.parent/audit['source_dataset'];assert digest(source)==audit['source_sha256']
        src=next(s for s in read(source)['support_pool'] if s['trajectory_id']==audit['source_trajectory_id'])
        events={e['id']:e for e in src['events']}
        for key,h in audit['event_hashes'].items():assert canonical_hash(events[key])==h
        policy={row['id']:row['text'] for row in d['policy']}
        assert all(txt==policy[k] for k,txt in audit['policies'].items())
        assert len({by_id[(task,q['trajectory_id'])]['pair_id'] for q in [q1,q2]})==1
        for order,q in enumerate([q1,q2]):
            row=by_id[(task,q['trajectory_id'])]
            assert read(BASE/'single'/task/(q['trajectory_id']+'.json'))=={**d,'queries':[q]}
            assert set(q)=={'trajectory_id','events'} and set(d)=={'task_id','domain','objective','objective_source','policy','endpoints','endpoint_policy_sources','queries'}
            assert canonical_hash(q)==row['query_sha256'] and expected[row['category']]==row['state']
            assert set(row['policy_ids'])<=set(policy) and set(row['event_ids'])=={e['id'] for e in q['events']}
            status_positions[(row['state'],order)]+=1
        assert abs(len(q1['events'][-1]['text'].split())-len(q2['events'][-1]['text'].split()))<=3
    assert len(labels)==len(by_id)==12 and len(audits)==6
    print({'queries':len(by_id),'sources':len(audits),'label_counts':dict(Counter(r['state'] for r in labels)),'truth_positions':dict(status_positions)})
if __name__=='__main__':main()
