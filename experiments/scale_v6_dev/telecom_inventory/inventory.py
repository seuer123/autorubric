"""Outcome-blind telecom census of official recorded runs. Persist only metadata and hashes."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import threading
import time
import urllib.error

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
SOURCE = EXP / 'scale_v2_dev/source_expansion'
sys.path[:0] = [str(SOURCE),str(EXP/'scale_v1')]
import audit_banking as upstream
from study_io import load, save, sha

plan = load(HERE / 'plan.json')
upstream.P = {**upstream.P,'domain':'telecom'}
upstream.BUDGET = plan['max_source_bytes']
net = upstream.Reader(None)
retries = Counter()
retry_lock = threading.Lock()


def recover(fn, tag, *args):
    for attempt in range(3):
        try:
            return fn(*args)
        except (OSError,urllib.error.URLError) as exc:
            if attempt == 2:
                raise
            with retry_lock:
                retries[type(exc).__name__] += 1
            time.sleep(1 + attempt)


def index():
    sub = plan['submissions']
    with ThreadPoolExecutor(max_workers=2) as pool:
        source = list(pool.map(lambda s:recover(upstream.metadata,s,net,s),sub))
    profiles = [s[0] for s in source]
    for k in ('release_version','source_commit','domain','user_simulator','trials','seed'):
        assert profiles[0][k] == profiles[1][k] and profiles[0][k] is not None, k
    assert profiles[0]['domain']=='telecom' and profiles[0]['agent']!=profiles[1]['agent']
    names = sorted(set(source[0][1])|set(source[1][1]))
    tasks = {}
    for task in names:
        same = task in source[0][1] and source[0][1].get(task)==source[1][1].get(task)
        slots = []
        for i,s in enumerate(source):
            for trial in (0,1,2):
                slot = s[2].get((task,trial))
                if slot and slot.get('listed_object'):
                    slots.append({'submission':sub[i],**slot})
        tasks[task] = dict(same_scenario=same,slots=slots)
    return dict(profiles=profiles,tasks=tasks,metadata_receipts=net.sources.copy())


def main():
    paths = [HERE/'plan.json',Path(__file__).resolve(),SOURCE/'audit_banking.py',SOURCE/'project_json.py',
             SOURCE/'banking_protocol.json',EXP/'scale_v1/study_io.py']
    repo = EXP.parent
    save(HERE/'protocol.lock.json',{'files':{str(p.relative_to(repo)):sha(p) for p in paths}})
    if not (HERE/'index.json').exists():
        save(HERE/'index.json',index())
    meta = load(HERE/'index.json')
    jobs = [(task,slot) for task,s in meta['tasks'].items() if s['same_scenario'] and len(s['slots'])==6 for slot in s['slots']]
    expected_bytes = sum(s['object_bytes'] for _,s in jobs)
    header_bytes = sum(x['bytes'] for x in meta['metadata_receipts'].values())
    if expected_bytes+header_bytes > plan['max_source_bytes']:
        raise ValueError('Extent of complete census exceeds the predeclared byte budget')
    def visit(pair):
        task,slot = pair
        output = HERE/'receipts'/(slot['id']+'.json')
        if output.is_file():
            receipt = load(output)
        else:
            receipt = recover(upstream.record,slot['id'],net,slot['submission'],slot)
            save(output,receipt)
        assert receipt['record_id']==slot['id'] and receipt['task_id']==task and receipt['trial']==slot['trial']
        assert receipt['submission']==slot['submission'] and receipt['source']==slot['object_source'] and receipt['native_bytes']==slot['object_bytes']
        return receipt
    with ThreadPoolExecutor(max_workers=10) as pool:
        rows = list(pool.map(visit,jobs))
    by_task = {}
    for row in rows:
        by_task.setdefault(row['task_id'],[]).append(row)
    labels = Counter()
    eligible = []
    for task,spec in meta['tasks'].items():
        group = by_task.get(task,[])
        if not spec['same_scenario'] or len(group)!=6:
            reason='unmatched_scenario_or_incomplete_index'
        elif any(len({r[k] for r in group})!=6 for k in ('record_id','native_sha256','visible_sequence_sha256')):
            reason='duplicate_in_task'
        elif any(r['terminal']!='user_stop' or r['tool_call_count']<1 or
                 not all(r['visible_message_counts'].get(role,0)>0 for role in ('assistant','tool','user')) for r in group):
            reason='incomplete_or_without_visible_interaction'
        else:
            reason='structurally_verified'
            eligible.append(task)
        labels[reason]+=1
    result = dict(profiles=meta['profiles'],indexed_task_union=len(meta['tasks']),six_indexed_scenario_matched_tasks=len(by_task),
                  verified_objects=len(rows),distinct_global_ids=len({r['record_id'] for r in rows}),
                  distinct_global_visible=len({r['visible_sequence_sha256'] for r in rows}),classification=dict(labels),
                  role_counts=dict(Counter(r['role'] for r in rows)),admissible_task_ids=eligible,
                  terminal_counts=dict(Counter(r['terminal'] for r in rows)),unique_object_bytes=expected_bytes,
                  metadata_bytes=header_bytes,retries_in_final_process=dict(retries),new_model_calls=0,
                  limitation='Source acquisition bytes count distinct successfully read objects and index pages, excluding partial failures. Eligibility is structural only. Separate seeds and source models do not imply independent task families. Do not claim validated C/R reference or transport of a policy based on these counts.')
    save(HERE/'census.json',result)
    save(HERE/'delivery.lock.json',{'files':{str(p.relative_to(HERE)):sha(p) for p in
         [HERE/'protocol.lock.json',HERE/'index.json',HERE/'census.json',*sorted((HERE/'receipts').glob('*.json'))]}})
    print('tasks',len(meta['tasks']),'objects',len(rows),'eligible',len(eligible),flush=True)


if __name__=='__main__':
    main()
