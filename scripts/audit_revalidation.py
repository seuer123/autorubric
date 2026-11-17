"""Audit saved study artifacts without executing a model or reading credentials."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.revalidation_jobs import BASE, load, save, out, task_dir, expanded_predictions, read_output
from lab.revalidation import STATES, conservative_select, validate_rubric


def main():
    protocol = load(BASE/'protocol.json')
    issues, jobs, task_audits = [], [], []
    if hashlib.sha256((BASE/'protocol.json').read_bytes()).hexdigest() != (BASE/'protocol.sha256').read_text().strip():
        issues.append('original_protocol_hash_changed')
    for folder, key in [('tool_inputs', 'artifacts'), ('coding_inputs', 'task_artifacts')]:
        for artifact in load(BASE/folder/'manifest.json')[key]:
            path = ROOT/artifact['path']
            if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != artifact['sha256']:
                issues.append('preparation_artifact_changed:'+artifact['path'])
    final_refs = load(BASE/'support_reference_final_manifest.json')
    expected_tasks = {task for tasks in protocol['tasks'].values() for task in tasks}
    ref_tasks = [row['task_id'] for row in final_refs['references']]
    if len(ref_tasks) != len(set(ref_tasks)) or set(ref_tasks) != expected_tasks:
        issues.append('final_reference_manifest_task_mismatch')
    total_reference_cells = 0
    for row in final_refs['references']:
        path = BASE/row['path']
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
            issues.append('final_reference_changed:'+row['task_id'])
            continue
        count = len(load(path)['judgments'])
        total_reference_cells += count
        if count != row['cells']:
            issues.append('final_reference_cell_count_mismatch:'+row['task_id'])
    if total_reference_cells != final_refs['total_cells']:
        issues.append('final_reference_total_mismatch')
    for request_file in sorted(BASE.glob('jobs/*/*/request.json')):
        request = load(request_file)
        packet_path = Path(request['input_path'])
        if hashlib.sha256(packet_path.read_bytes()).hexdigest() != request['input_sha256']:
            issues.append(str(request_file)+':packet_changed')
        output = Path(request['output_path'])
        failed=output.exists() and load(output).get('status')=='failure'
        jobs.append({'task_id':request['task_id'],'phase':request['phase'],'complete':output.exists() and not failed,
                     'failed_attempt_preserved':failed,
                     'requested_model':request['requested_model'],'resolved_snapshot':None,
                     'read_manifest_present': bool(load(output).get('read_manifest')) if output.exists() else False})
    for domain,tasks in protocol['tasks'].items():
        for task in tasks:
            d=task_dir(task); packet=load(d/'full.json')
            norms={x['id'] for x in packet['norm_inventory']}
            local=[]
            frozen=BASE/'freezes'/(task+'.json')
            if not frozen.exists():local.append('freeze:missing')
            else:
                for rel,expected_hash in load(frozen)['sha256'].items():
                    if hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()!=expected_hash:
                        local.append('freeze:changed:'+rel)
            for arm in ('M','F','R','L','G'):
                if not out(task,arm).exists():
                    local.append(arm+':missing'); continue
                local.extend(arm+':'+e for e in validate_rubric(load(out(task,arm)),packet))
            for phase,trajectories in [('support_check',packet['supports']),
                                       ('query_check',load(d/'queries.json')['queries']),
                                       ('query_reference',load(d/'queries.json')['queries'])]:
                if not out(task,phase).exists():
                    local.append(phase+':missing'); continue
                input_packet=load(out(task,phase).parent/'packet.json')
                raw=read_output(task,phase)['judgments']
                if phase=='query_reference':
                    expected={(t['id'],r) for t in trajectories for r in norms}
                    actual=[(r.get('trajectory_id'),r.get('requirement_id')) for r in raw]
                else:
                    expected={(c,t['id'],r['requirement_id']) for c,rs in input_packet['rubrics'].items()
                              for t in trajectories for r in rs}
                    actual=[(r.get('candidate'),r.get('trajectory_id'),r.get('requirement_id')) for r in raw]
                if len(actual)!=len(set(actual)) or set(actual)!=expected:
                    local.append(phase+':grid_mismatch')
                event_ids={t['id']:{e['id'] for e in t['events']} for t in trajectories}
                for row in raw:
                    if row.get('state') not in STATES:
                        local.append(phase+':invalid_state')
                    if any(e not in event_ids.get(row.get('trajectory_id'),set()) for e in row.get('evidence',[])):
                        local.append(phase+':invalid_evidence:'+str(row.get('trajectory_id'))+':'+str(row.get('requirement_id')))
            if all(out(task,p).exists() for p in ('F','R','L')):
                alternatives=[load(out(task,a))['criteria'] for a in ('F','R')]
                for criterion in load(out(task,'L'))['criteria']:
                    if not any(criterion==c for cs in alternatives for c in cs):
                        local.append('L:invented_third_candidate:'+criterion['requirement_id'])
            if all(out(task,p).exists() for p in ('F','R','G','support_check')):
                recomputed=conservative_select(load(out(task,'F')),load(out(task,'R')),
                    expanded_predictions(task,'support_check'),load(d/'support_reference.json')['judgments'],packet)
                if recomputed!=load(out(task,'G')):
                    local.append('G:recompute_mismatch')
            task_audits.append({'task_id':task,'domain':domain,'issues':local})
            issues.extend(task+':'+e for e in local)
    db=sqlite3.connect('file:'+str(ROOT/'var/lab.sqlite3')+'?mode=ro',uri=True)
    rows=db.execute('SELECT id,phase,task_id,request_hash,amount,status,payload FROM calls ORDER BY id').fetchall()
    after={'call_count':len(rows),'amount_sum_usd':sum(float(r[4]) for r in rows),
           'calls_sha256':hashlib.sha256(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()}
    before=load(BASE/'before_ledger.json')
    save(BASE/'after_ledger.json',after)
    if after!=before:issues.append('historical_api_ledger_changed')
    report={'passed':not issues,'issues':issues,'jobs':jobs,'tasks':task_audits,
            'model_jobs_completed':sum(j['complete'] for j in jobs),'model_jobs_prepared':len(jobs),
            'failed_attempts_preserved':sum(j['failed_attempt_preserved'] for j in jobs),
            'additional_worker_failure_relays':[str(p.relative_to(ROOT)) for p in BASE.glob('jobs/*/*/worker_failure_relay_*.json')],
            'historical_api_ledger_unchanged':after==before,'api_new_calls':after['call_count']-before['call_count'],
            'limitations':['Checks prove structure, provenance and recomputation, not semantic correctness.',
                           'Read boundaries logical, not operating-system isolation.',
                           'Resolved model snapshots and actual token usage not supplied by subagent tools.']}
    save(BASE/'execution_audit.json',report)
    print(json.dumps({k:v for k,v in report.items() if k not in ('jobs','tasks')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
