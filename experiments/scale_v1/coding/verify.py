"""Verify frozen, publicly sourced development materials offline; no outcome reads."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent
def load(p):
    return json.loads(p.read_text())
def sha(p):
    return sha256(p.read_bytes()).hexdigest()

def audit():
    index=load(HERE/'candidate_index.json')
    slate=load(HERE/'slate_freeze.json')
    assert sha(HERE/'candidate_index.json')==slate['candidate_index_sha256']
    assert sha(HERE/'protocol.json')==slate['protocol_sha256']
    tasks=load(HERE/'development.json')['tasks']
    reserve=load(HERE/'reserve_index.json')['tasks']
    attempts=load(HERE/'acquisition_audit.json')
    ids={t['task_id'] for t in tasks}
    holdout={t['task_id'] for t in reserve}
    assert not ids & holdout
    assert not (set(index['history']) & (ids|holdout))
    assert {t['task_id'] for t in attempts}|holdout=={t['task_id'] for t in index['ranked']}
    assert {t['task_id'] for t in attempts if t['accepted']}==ids
    counters=Counter()
    file_sha={}
    for t in tasks:
        ip,pp,qp=[HERE/t[k] for k in ['issue_path','pool_path','query_manifest_path']]
        assert load(ip)['instance_id']==t['task_id']
        pool=load(pp)['candidates']
        assert len(pool)==t['pool_count']>=3 and t['select_k']==2
        queries=load(qp)['queries']
        assert len(queries)==t['query_count']>=1
        assert len({m['source_model_label'] for m in pool+queries})==len(pool)+len(queries)
        assert len({m['behavior_sha256'] for m in pool+queries})==len(pool)+len(queries)
        for p in [ip,pp,qp]:
            file_sha[str(p.relative_to(HERE))]=sha(p)
        for traj in pool+queries:
            p=HERE/traj['path']; actual=sha(p)
            assert actual==traj['material_sha256'] and p.stat().st_size==traj['material_bytes']
            material=load(p); events=material['events']
            assert material['instance_id']==t['task_id'] and len({e['event_id'] for e in events})==len(events)
            assert sha256(material['submitted_patch'].encode()).hexdigest()==traj['patch_sha256']
            assert traj['descriptors']['action_count'] and traj['descriptors']['observation_count']
            counters['projected_bytes']+=p.stat().st_size
            counters['retained_native_bytes']+=traj['index_bytes']
            counters['stored_'+traj['role']]+=1
            file_sha[str(p.relative_to(HERE))]=actual
        for q in queries:
            up=q['upstream']
            assert up['official_labels_read'] is False
            counters['official_report_head_200']+=int(up['artifacts']['report.json'].get('http_status')==200)
            if up['report_reference_available']:
                assert up['exact_bytes_via_sha256'] and up['artifacts']['patch.diff']['sha256']==q['patch_sha256']
                counters['usable_published_reference_locator']+=1
    counts=dict(counters)
    statuses=Counter(r['status'] for a in attempts for r in a['trajectories'])
    counts.update(development_tasks=len(tasks),repos=len({r['repo'] for r in tasks}),metadata_only_reserve=len(reserve),
                  historical_task_ids_excluded=len(index['history']),metadata_eligible=len(index['ranked']),
                  acquisition_attempted_tasks=len(attempts),trajectory_attempt_statuses=dict(statuses))
    assert len(tasks)==10 and len(ids)==10 and len(holdout)==len(reserve)
    output={'status':'passed','counts':counts,
            'cost':{'paid_model_api_calls':0,'paid_model_api_charge':0,'unit':'USD','reason':'No model API called. Static public artifact acquisition, projection and offline verification only. Assistant subscription consumption unmetered.'},
            'reference_boundary':'Official report bodies, reference labels and hidden test columns never read. HEAD availability is an addressability check, not successful parse of an outcome.',
            'files_sha256':file_sha,'index_sha256':{n:sha(HERE/n) for n in ['protocol.json','slate_freeze.json','candidate_index.json','reserve_index.json','development.json','acquisition_audit.json']}}
    (HERE/'validation.json').write_text(json.dumps(output,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(counts,ensure_ascii=False,indent=2))
if __name__=='__main__':
    audit()
