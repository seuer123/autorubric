"""Replay archived, version-matched calls. Keep model logs and benchmark checks separate."""
import argparse
import ast
import csv
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
OUT = ROOT / 'private' / 'historical'
sys.path.insert(0, str(REPO))
from scripts.import_tau import completion_status
from trajectory_pipeline import tau, protocol


def read_tasks(source, domain):
    tau._load(source, domain)
    module = ast.parse((source / domain / 'tasks_test.py').read_bytes())
    tasks = next(n.value.elts for n in module.body if isinstance(n, ast.Assign))
    return [{k.arg: ast.literal_eval(k.value) if k.arg != 'actions' else
             [{v.arg: ast.literal_eval(v.value) for v in x.keywords} for x in k.value.elts]
             for k in n.keywords if k.arg != 'annotator'} for n in tasks]


def messages(record):
    """External actions, receipts and dialogue only. No system or scratchpad."""
    pending = {}
    visible = []
    for m in record['traj']:
        role = m['role']
        if role == 'system':
            continue
        if role == 'tool':
            key = m['tool_call_id']
            if list(pending)[0] != key:
                raise ValueError('unordered receipts')
            f = pending.pop(key)
            if f['name'] != m['name']:
                raise ValueError('tool name')
            if f['name'] != 'think':
                args = f['arguments']
                visible.append(dict(role='tool', name=f['name'],
                                    arguments=json.loads(args) if isinstance(args, str) else args,
                                    receipt=m['content']))
        elif m.get('tool_calls'):
            for c in m['tool_calls']:
                if c['id'] in pending:
                    raise ValueError('duplicate call')
                pending[c['id']] = c['function']
        elif role in ('user', 'assistant') and not pending:
            visible.append(dict(role=role, content=m.get('content') or ''))
        else:
            raise ValueError('unexpected role')
    if pending:
        raise ValueError('missing response')
    return visible


def replay(item):
    options, task_id, model, record = item
    _, domain, index = task_id.split('-')
    policy, tools, scenarios, data = tau._load(tau._source(options), domain)
    task = tau._manifest(domain, int(index), policy, tools)
    gold = protocol.read(ROOT / 'private' / 'tau' / (task_id + '.json'))
    assert gold['task_id'] == task_id and gold['revision'] == tau.REVISION
    try:
        events = messages(record)
        trace = []
        replies = []
        with tau.open_env(task, options, lambda _: '', 0) as env:
            for m in events:
                if m['role'] == 'tool':
                    receipt, done = env.act(dict(name=m['name'], arguments=m['arguments']))
                    if done or receipt != 'Tool: ' + m['receipt']:
                        return 'receipt_mismatch', None
                    trace.append(m['name'])
                elif m['role'] == 'assistant':
                    replies.append(m['content'].lower().replace(',', ''))
            final = protocol.digest(env.data)
    except (KeyError, TypeError, ValueError, IndexError, ArithmeticError):
        return 'invalid_call_or_order', None
    db = final == gold['final_sha256']
    reply = all(any(output.lower() in text for text in replies)
                for output in gold['required_reply_fragments'])
    if record['reward'] != float(db and reply):
        return 'reward_mismatch', None
    return 'verified', dict(task=task_id, model=model, trial=record['trial'], db=db, reply=reply,
                            passed=db and reply, trace=trace, final_sha256=final, events=events,
                            archive_record_sha256=protocol.digest(record))


def dump_csv(name, rows):
    with (ROOT / name).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('source_dir', type=Path)
    cli.add_argument('archive', type=Path)
    cli.add_argument('--workers', type=int, default=4)
    args = cli.parse_args()
    options = dict(source_dir=args.source_dir)
    source = tau._source(options)
    with (ROOT / 'tau/tasks.csv').open() as f:
        cases = {r['task_id']: r for r in csv.DictReader(f)
                 if r['paired'] == '1' and r['stratum'] == 'state_or_reply'}
    assert len(cases) == 121
    defs = {d: read_tasks(source, d) for d in tau.COUNTS}
    files = protocol.read(ROOT / 'archive_sources.json')
    todo, counts, keys = [], Counter(), set()
    verified = defaultdict(list)
    for name, expected in files.items():
        raw = (args.archive / name).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f'archive mismatch {name}')
        model, d = name[:-5].rsplit('-', 1)
        for row in json.loads(raw):
            task = f"tau-{d}-{row['task_id']}"
            key = (task, model, row['trial'])
            assert key not in keys
            keys.add(key)
            if row['info']['task'] != defs[d][row['task_id']]:
                counts['version_mismatch'] += 1
            elif task not in cases:
                counts['outside_main'] += 1
            elif completion_status(row) != (True, 'simulator_stop'):
                counts['handoff_or_incomplete'] += 1
            else:
                todo.append((options, task, model, row))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for status, row in pool.map(replay, todo, chunksize=4):
            counts[status] += 1
            if row:
                verified[row['task']].append(row)
    assert sum(counts.values()) == len(keys) == 1980
    OUT.mkdir(parents=True, exist_ok=True)
    pairs, census = [], []
    for task, r in cases.items():
        pos = [v for v in verified[task] if v['passed']]
        neg = [v for v in verified[task] if not v['passed']]
        census.append(dict(task_id=task, positive=len(pos), negative=len(neg)))
        if not pos or not neg:
            continue
        p, n = min(product(pos, neg), key=lambda pn: (
            pn[0]['model'] != pn[1]['model'], pn[0]['trial'], pn[1]['trial'], pn[0]['model'], pn[1]['model']))
        assert p['archive_record_sha256'] != n['archive_record_sha256']
        ids = {x['archive_record_sha256'] for x in (p, n)}
        pool = [x for x in verified[task] if x['archive_record_sha256'] not in ids]
        order = lambda x: protocol.digest([20261214, task, x['model'], x['trial']])
        support = sorted(pool, key=order)[:2]
        assert len(support) == 2
        (OUT / (task + '.support.json')).write_text(json.dumps(support, ensure_ascii=False) + '\n')
        seq_p, seq_n = '|'.join(p['trace']), '|'.join(n['trace'])
        mismatch = '|'.join(k for k in ('db', 'reply') if not n[k])
        pairs.append(dict(task_id=task, positive_model=p['model'], pos_trial=p['trial'],
                          negative_model=n['model'], neg_trial=n['trial'], failed_check=mismatch,
                          reference_tools=r['tool_sequence'], positive_tools=seq_p, negative_tools=seq_n,
                          positive_exact=int(seq_p == r['tool_sequence']), same_tools=int(seq_p == seq_n)))
        (OUT / (task + '.json')).write_text(json.dumps(
            dict(kind='archival_replay_audit_only', task_id=task, positive=p, negative=n),
            ensure_ascii=False, indent=2) + '\n')
    dump_csv('historical_pairs.csv', pairs)
    dump_csv('historical_coverage.csv', census)
    result = dict(source_records=len(keys), outcomes=dict(counts), main_tasks=len(cases),
                  paired=len(pairs), same_model=sum(r['positive_model'] == r['negative_model'] for r in pairs),
                  same_tools=sum(r['same_tools'] for r in pairs), positive_exact=sum(r['positive_exact'] for r in pairs),
                  by_domain=dict(Counter(r['task_id'].split('-')[1] for r in pairs)),
                  negative_checks=dict(Counter(r['failed_check'] for r in pairs)))
    (ROOT / 'historical_summary.json').write_text(json.dumps(result, indent=2) + '\n')
    print(result)


if __name__ == '__main__':
    main()
