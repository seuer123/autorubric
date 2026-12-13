"""Materialize reference vs single-omission counterfactuals with fresh receipts."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from pathlib import Path
import json

from select_pairs import ROOT, read_csv, write_csv
from tau.replay import tau, protocol, no_model, references, check

OUT = ROOT / 'private/controlled'


def materialize(item):
    task, options, official = item
    key = task['id']
    original = protocol.read(ROOT / 'private/tau' / (key + '.json'))
    actions, outputs = official
    check(original['task_id'] == key and not original['error_positions'], key)
    check([x['request'] for x in original['steps']] == actions, key)
    check(original['required_reply_fragments'] == outputs and len(original['omissions']) == len(actions), key)
    cases, rows = [], []
    for i, action in enumerate(actions, 1):
        prior = original['omissions'][i-1]
        trace = []
        done = False
        with tau.open_env(task, options, no_model, 0) as env:
            for j, call in enumerate(actions, 1):
                if i == j:
                    continue
                check(not done, key)
                receipt, done = env.act(call)
                check(not receipt.startswith('Tool: Error:'), key)
                trace.append(dict(source_step=j, request=call, receipt=receipt, terminated=done))
            final = protocol.digest(env.data)
        check(prior == dict(omitted=i, final_sha256=final, errors=[], terminated_by_tool=done), key)
        changed = final != original['final_sha256']
        cases.append(dict(omitted_step=i, final_sha256=final, steps=trace, database_mismatch=changed))
        rows.append(dict(omitted=i, database_mismatch=changed, tool=action['name']))
    if cases:
        payload = dict(task_id=key, kind='synthetic_single_omissions_not_model_logs',
                       reference=original['steps'], reference_final_sha256=original['final_sha256'],
                       has_separate_reply_check=bool(outputs), variants=cases)
        (OUT / (key + '.json')).write_bytes(protocol.encode(payload) + b'\n')
    return key, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('upstream', type=Path)
    ap.add_argument('--workers', type=int, default=4)
    args = ap.parse_args()
    options = dict(source_dir=args.upstream)
    tasks = {r['task_id']: r for r in read_csv(ROOT / 'tau/tasks.csv')
             if r['paired'] == '1' and r['stratum'] == 'state_or_reply'}
    matching = {r['task_id']: r for r in read_csv(ROOT / 'audit_pairs.csv')}
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = list(tau.prepare(options))
    check(protocol.digest(manifest) == protocol.read(
        ROOT.parent / 'local_14770_20261213/source/manifests/checksums.json')['tau']['tasks_sha256'], 'manifest')
    defs = {d: references(tau._source(options), d) for d in tau.COUNTS}
    jobs = [(t, options, defs[t['payload']['domain']][t['payload']['index']])
            for t in manifest if t['id'] in tasks]
    table = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for key, rows in pool.map(materialize, jobs):
            diffs = [r for r in rows if r['database_mismatch']]
            same = len(rows) - len(diffs)
            check(same == int(tasks[key]['omissions_same']), key)
            check(len(diffs) == int(tasks[key]['omissions_changed']), key)
            pair = matching.get(key, {})
            table.append(dict(task_id=key, required_reply=tasks[key]['required_reply'],
                              official_tools=tasks[key]['tool_sequence'], changed=len(diffs), unchanged=same,
                              mismatch_steps='|'.join(str(r['omitted']) for r in diffs),
                              diagnostic_pass_id=pair.get('positive_job',''),
                              diagnostic_fail_id=pair.get('negative_job','')))
    check(len(table) == 121 and sum(r['changed'] for r in table) == 205, 'totals')
    write_csv(ROOT / 'controlled.csv', table)
    print(Counter((bool(r['changed']),bool(r['diagnostic_pass_id'])) for r in table))


if __name__ == '__main__':
    main()
