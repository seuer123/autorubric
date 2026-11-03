"""Audit research artifacts and resource provenance, without calling a model."""
import hashlib
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from prepare_coding_jobs import load, save, sha


def main():
    out = ROOT / 'experiments/coding_pilot'
    plan = load(ROOT / 'research/coding_pilot/selection_plan_final.json')
    tasks = [t['instance_id'] for t in plan['tasks'] if t['split'] == 'test']
    jobs, errors, citations = [], [], Counter()
    for request_path in sorted((out / 'jobs').rglob('request.json')):
        req = load(request_path)
        packet_path = Path(req['input_path'])
        packet = load(packet_path)
        if sha(packet_path) != req['input_sha256']:
            errors.append({'request': str(request_path.relative_to(ROOT)), 'kind': 'input_hash_mismatch'})
        output_path = Path(req['output_path'])
        row = {'request': str(request_path.relative_to(ROOT)), 'phase': req.get('phase'),
               'task_id': req.get('task_id'), 'method_id': req.get('method_id'),
               'requested_model': req['requested_model'], 'reasoning_effort': req['reasoning_effort'],
               'input_bytes': packet_path.stat().st_size, 'input_sha256': sha(packet_path),
               'output_saved': output_path.exists(), 'service_tokens': None, 'resolved_model_snapshot': None,
               'is_model_authoring_job': req['requested_model'] != 'deterministic_compiler_of_codex_pool'}
        retry = request_path.with_name('completion_retry.json')
        row['extra_completion_turns'] = int(retry.exists())
        if output_path.exists():
            generated = load(output_path)
            row['output_sha256'] = sha(output_path)
            row['output_bytes'] = output_path.stat().st_size
            row['read_manifest_present'] = bool(generated.get('read_manifest'))
            if not row['read_manifest_present']:
                errors.append({'request': row['request'], 'kind': 'missing_read_manifest'})
            if req.get('phase') == 'generation' and req['task_id'] in tasks:
                for criterion in generated['criteria']:
                    for source in criterion.get('source_spans', []):
                        citations['total'] += 1
                        valid = bool(source.get('quote')) and source['source_id'] in packet['sources'] and source['quote'] in packet['sources'][source['source_id']]
                        citations['exact'] += valid
                        if not valid:
                            errors.append({'request': row['request'], 'kind': 'invalid_norm_quote', 'criterion': criterion['id']})
        jobs.append(row)
    fairness = []
    for task in tasks:
        packets = {m: load(out / 'jobs/generation' / task / m / 'packet.json') for m in 'ABCDEF'}
        same_sources = all(packets[m]['sources'] == packets['A']['sources'] for m in 'ABCDEF')
        de = dict(packets['D']); ee = dict(packets['E']); ff = dict(packets['F'])
        for p in (de, ee, ff):
            p.pop('method_id', None)
        same_control_information = de == ee == ff
        frozen = load(out / 'freezes' / (task + '.json'))
        freezes_valid = all(sha(out / 'jobs/generation' / task / m / 'output.json') == frozen['methods'][m]['output_sha256'] for m in 'ABCDEF')
        fairness.append({'task_id': task, 'sources_identical_A_to_F': same_sources,
                         'D_E_F_packets_identical_except_method_id': same_control_information,
                         'all_frozen_outputs_unchanged': freezes_valid,
                         'query_and_support_source_models_disjoint': not ({r['model'] for r in plan['trajectories'] if r['instance_id'] == task and r['role'] == 'query'} & {r['model'] for r in plan['trajectories'] if r['instance_id'] == task and r['role'] == 'support'})})
        if not (same_sources and same_control_information and freezes_valid):
            errors.append({'task_id': task, 'kind': 'fairness_audit_failed'})
    save(out / 'execution_audit.json', {'jobs': jobs, 'normative_exact_quote_audit': dict(citations),
        'fairness': fairness, 'errors': errors, 'limitations': [
            'Input bytes are observed files, not exact service token usage; repeated source text can be deduplicated after exact comparison.',
            'Requested model labels are available; service-resolved snapshot and quota consumption are not.',
            'Read manifests are executor declarations and local audits, not OS-enforced data isolation.',
            'A native Codex task may use multiple internal model/tool turns. Job count is not API-call count.',
            'F compiler skips model prediction/reference stages for singleton pools; it does not use a final authoring model job.'],
        'recorded_model_jobs': sum(r['is_model_authoring_job'] for r in jobs),
        'deterministic_compiler_jobs': sum(not r['is_model_authoring_job'] for r in jobs),
        'extra_completion_turns': sum(r['extra_completion_turns'] for r in jobs)})
    baseline = load(out / 'before_ledger.json')
    with sqlite3.connect('file:' + str(ROOT / 'var/lab.sqlite3') + '?mode=ro', uri=True) as db:
        ledger_rows = db.execute('SELECT id,phase,task_id,amount,status FROM calls ORDER BY id').fetchall()
    digest = hashlib.sha256(json.dumps(ledger_rows, ensure_ascii=False).encode()).hexdigest()
    amount = sum(r[3] for r in ledger_rows)
    save(out / 'after_ledger.json', {'calls': len(ledger_rows), 'ledger_usd': amount,
         'calls_digest': digest, 'baseline_calls': baseline['calls'], 'baseline_ledger_usd': baseline['ledger_usd'],
         'new_call_count': len(ledger_rows) - baseline['calls'], 'new_ledger_usd': round(amount - baseline['ledger_usd'], 10),
         'unchanged': digest == baseline['calls_digest'],
         'digest_definition': 'sha256(json.dumps(SELECT id,phase,task_id,amount,status FROM calls ORDER BY id, ensure_ascii=False))',
         'scope': 'Repository API ledger plus executed workflow; native Codex quota is not an API invoice.'})
    print(json.dumps({'jobs': len(jobs), 'errors': errors, 'norm_quotes': dict(citations)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
