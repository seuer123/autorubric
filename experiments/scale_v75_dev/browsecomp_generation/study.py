"""Run the matched-pair generation ablation without loading reference outcomes."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
ROOT = EXPERIMENTS.parent
V74 = EXPERIMENTS / 'scale_v74_dev/browsecomp_pair_pilot'
SUPPORT = V74 / 'support_document_aware'
QUERY = HERE / 'query_document_aware'
V1 = EXPERIMENTS / 'scale_v1'
sys.path.insert(0, str(V1))
import run_study as worker
from study_io import key, load, packed, save, sha


ARMS = ('B', 'C')
TASKS = tuple(f'bcp_cal{i:03}' for i in range(1, 25))
STATES = {'supported', 'contradicted', 'unknown', 'not_delivered', 'not_applicable'}
PINNED = {
    V74 / 'comparison.json': '71038c1f8ed9bd0b2985b37eb6dceefaec1e12148d3f89633d71650fbf9b5071',
    SUPPORT / 'material.lock.json': 'f5398ac712d3de7b397f3a3522944704bae0d680c41cb841b4fb30ce536d502e',
    V1 / 'run_study.py': 'c13713c1428e42b07a676e4279b57a604d6d2308abf64fc33c9bc73e3d9b74d5',
    V1 / 'study_io.py': '3de7e9037894d11e6165c5f8de3f5c20bb56add68595d1e0cbd320c293d9342c',
}
CAP = {'gen': 78_000, 'score': 42_000}
BASE = worker.POLICY + (
    ' Write a strong task-specific rubric to judge the factual answer reported to the user in a DIFFERENT execution of this question.'
    ' Treat the question as the authority for requested facts and constraints. The two supplied histories are examples. Their answers are not reference answers.'
    ' Cover applicability, correctness, contradictory evidence, alternate valid answers and insufficient evidence. Do not assert a canonical answer or require one search path.'
    ' Return exactly {"rule":"one English rubric, at most 120 words"}.'
)
GEN = {
    'B': ' Use both histories to consider typical errors, useful evidence, and legitimate approaches. Refine the rule so another judge can use it with an independent execution.',
    'C': ' From the two histories identify where a near-match could mislead. In the rule name the distinguishing task conditions and require evidence for the same entity, relation, time and scope. Specify when two sources can be joined, what would contradict the reported answer, and what remains unresolved. Historical facts are never evidence on the future run.',
}
SCORE = worker.POLICY + (
    ' Judge the binding final answer in this independent execution under the frozen rubric. Use only the visible question, delivered final, and returned document excerpts.'
    ' Distinguish evidence about the same entity and requested conditions from neighboring facts, result rankings, searches, or unverified source references. Never use prior knowledge, a guessed official answer, or a missing excerpt as affirmative evidence.'
    ' Use supported when the visible evidence supports all material requested facts in the answer. Use contradicted when a material answer claim is incompatible with observed evidence about the same entity and relevant conditions. Use unknown when the available evidence is incomplete. Use not_delivered if no final can be bound. Use not_applicable only if no factual answer was requested.'
    ' For either directional decision quote the delivered claim exactly and cite up to five exact contiguous snippets from visible document excerpts. Record native pos and doc_id for each. Multiple snippets can jointly support a chain.'
    ' Return {"state":"supported|contradicted|unknown|not_delivered|not_applicable","reason":"at most 45 words","claim_quote":"exact final clause or empty string","witnesses":[{"pos":1,"doc_id":"id","quote":"exact excerpt"}]}.'
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def seal(name, files):
    path = HERE / name
    save(path, {'files': {str(p.relative_to(ROOT)): sha(p) for p in sorted(set(files))}})
    return path


def verify(name):
    path = HERE / name
    for filename, digest in load(path)['files'].items():
        item = (ROOT / filename).resolve()
        require(item.is_relative_to(ROOT) and sha(item) == digest, f'Frozen input changed: {filename}')
    return path


def material(directory):
    files = load(directory / 'material.lock.json')['files']
    for name, digest in files.items():
        path = (directory / name).resolve()
        require(path.is_relative_to(directory) and sha(path) == digest, f'Material changed: {name}')
    require('manifest.json' in files, 'Missing frozen manifest')
    return load(directory / 'manifest.json')['rows'], files


def read_packet(directory, row, files):
    name = row['packet']
    require(row['status'] == 'ready' and files[name] == row['packet_sha256'], 'Material row not bound')
    path = directory / name
    require(path.stat().st_size <= 36_000, 'Single trace is above the shared projection cap')
    packet = load(path)
    require(packet['task'] == row['task'] and packet['slot'] == row['slot'], 'Mismatched projection')
    return packet


def trace_view(packet):
    return {k: packet[k] for k in ('events', 'final', 'omitted_public_positions', 'termination')}


def put(phase, packet):
    payload = packed({k: v for k, v in packet.items() if k != 'instruction'})
    wire = packet['instruction'] + '\n<protocol_data>\n' + payload + '\n</protocol_data>'
    size = len(wire.encode())
    require(size <= CAP[phase], 'Model input exceeded shared byte cap')
    ident = key(packet)
    path = HERE / f'{phase}_inputs' / (ident + '.json')
    save(path, packet)
    return {'key': ident, 'prompt_bytes': size}


def paths(phase, folder):
    return sorted((HERE / f'{phase}_{folder}').glob('*.json'))


def prepare():
    for path, digest in PINNED.items():
        require(sha(path) == digest, f'Dependency changed: {path.name}')
    require(worker.MODEL == 'gpt-6.2-astra', 'Model configuration changed')
    roster = load(V74 / 'comparison.json')['rows']
    support_rows, files = material(SUPPORT)
    supports = {(r['task'], r['slot']): r for r in support_rows}
    require(tuple(r['task'] for r in roster) == TASKS, 'V74 roster differs')
    require(len(support_rows) == 72 and set(supports) == {(t, s) for t in TASKS for s in ('S1', 'S2', 'S3')}, 'Support grid differs')
    plan = []
    for item in roster:
        task = item['task']
        pair = item['document_aware']['coverage']
        require(len(set(pair)) == 2, 'Pair must have two distinct histories')
        rows = [supports[task, slot] for slot in pair]
        first, second = [read_packet(SUPPORT, row, files) for row in rows]
        require(first['question'] == second['question'], 'Support question differs')
        packet = {'question': first['question'], 'histories': [trace_view(first), trace_view(second)]}
        arms = {arm: put('gen', {'instruction': BASE + GEN[arm], **packet}) for arm in ARMS}
        plan.append({'task': task, 'pair': pair, 'pair_sha256': [r['packet_sha256'] for r in rows], 'gen': arms})
    plan_path = HERE / 'generation_plan.json'
    save(plan_path, plan)
    lock = seal('design.lock.json', [Path(__file__), HERE / 'protocol.json', plan_path, *PINNED,
                                     *(SUPPORT / name for name in files), *paths('gen', 'inputs')])
    print('generation positions', len(plan) * len(ARMS), 'design', sha(lock), flush=True)
    return plan


def check(raw, phase, packet):
    require(len(raw.encode()) <= 7_200, 'Oversize response')
    data = raw.strip()
    if data.startswith('```') and data.endswith('```'):
        data = data.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    output = json.loads(data)
    require(isinstance(output, dict), 'Expected one response object')
    if phase == 'gen':
        rule = output['rule']
        require(set(output) == {'rule'} and isinstance(rule, str) and 5 <= len(rule.split()) <= 120, 'Invalid frozen rule')
        return output

    state, reason, claim, witnesses = (output[k] for k in ('state', 'reason', 'claim_quote', 'witnesses'))
    require(state in STATES and isinstance(reason, str) and 1 <= len(reason.split()) <= 45, 'Invalid score state or reason')
    require(isinstance(claim, str) and isinstance(witnesses, list) and len(witnesses) <= 5, 'Invalid score evidence syntax')
    trace = packet['execution']
    final = trace['final'].get('text')
    claim_exact = isinstance(final, str) and 3 <= len(claim) <= 420 and claim in final
    blocks = {(event['pos'], block['doc_id']): block['excerpts'] for event in trace['events']
              for block in event.get('document_excerpt_blocks', [])}
    accepted = []
    for item in witnesses:
        if not isinstance(item, dict) or set(item) != {'pos', 'doc_id', 'quote'}:
            continue
        pos, doc, quote = item['pos'], item['doc_id'], item['quote']
        if type(pos) is int and isinstance(doc, str) and isinstance(quote, str) and 8 <= len(quote) <= 420:
            if any(quote in excerpt['text'] for excerpt in blocks.get((pos, doc), [])):
                accepted.append(item)
    effective = state
    if state in {'supported', 'contradicted'} and (not claim_exact or not accepted):
        effective = 'unknown'
    return {'state': effective, 'model_state': state, 'reason': reason, 'claim_quote': claim if claim_exact else '',
            'witnesses': accepted, 'witnesses_rejected': len(witnesses) - len(accepted)}


def outcome(phase, job):
    if job is None:
        return None
    ident = job['key']
    path = HERE / f'{phase}_outputs' / (ident + '.json')
    if not path.exists():
        return None
    record = load(path)
    packet = load(HERE / f'{phase}_inputs' / (ident + '.json'))
    require(record['packet_sha256'] == key(packet) == ident and not record['tool_events'], 'Output binding differs')
    result = check(record['raw'], phase, packet)
    require(result == record['output'], 'Output no longer validates')
    return result


def run(phase, plan, workers):
    worker.checked_obj = check
    worker.jdir = lambda _: HERE
    os.environ['SCALE_JOB_WORK'] = str(HERE / 'workers')
    jobs = sorted({job['key'] for r in plan for job in r[phase].values() if job is not None})
    print(phase, 'physical requests', len(jobs), flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker.call_job, ('v75', phase, ident)) for ident in jobs]
        for i, future in enumerate(as_completed(futures), 1):
            print(phase, i, future.result(), flush=True)


def phase_files(phase):
    return [*paths(phase, 'inputs'), *paths(phase, 'outputs'), *sorted((HERE / 'attempts' / phase).glob('*/[12].json'))]


def scoring_plan():
    generation = verify('generation.lock.json')
    plan = load(HERE / 'generation_plan.json')
    rows, files = material(QUERY)
    require(tuple(r['task'] for r in rows) == TASKS and all(r['slot'] == 'Q1' for r in rows), 'Wrong independent evaluation grid')
    output = []
    for task, row in zip(plan, rows, strict=True):
        recorded = read_packet(QUERY, row, files)
        support_input = load(HERE / 'gen_inputs' / (task['gen']['B']['key'] + '.json'))
        require(recorded['question'] == support_input['question'], 'Support and Query questions differ')
        packet = {'instruction': SCORE, 'question': recorded['question'], 'execution': trace_view(recorded)}
        scores = {}
        for arm, job in task['gen'].items():
            rule = outcome('gen', job)
            scores[arm] = put('score', {**packet, **rule}) if rule else None
        output.append({**task, 'score': scores, 'query_sha256': row['packet_sha256']})
    path = HERE / 'scoring_plan.json'
    save(path, output)
    lock = seal('score_inputs.lock.json', [generation, path, QUERY / 'material.lock.json',
                                           *(QUERY / name for name in files), *paths('score', 'inputs')])
    print('scoring positions', len(output) * len(ARMS), 'lock', sha(lock), flush=True)
    return output


def costs(phase, jobs):
    counts, usage = Counter(), Counter()
    for job in jobs:
        for path in sorted((HERE / 'attempts' / phase / job['key']).glob('[12].json')):
            record = load(path)
            counts.update(attempts=1, failed=record['status'] != 'ok', unmetered=not record.get('usage'),
                          prompt_bytes=job['prompt_bytes'])
            usage.update(record.get('usage', {}))
    return {**counts, 'reported_tokens': dict(usage)}


def frozen_predictions(plan):
    rows = [{'task': task['task'], 'arms': {arm: outcome('score', task['score'][arm]) for arm in ARMS}} for task in plan]
    cost_summary = {}
    for phase in ('gen', 'score'):
        arms = {arm: [task[phase][arm] for task in plan if task[phase][arm]] for arm in ARMS}
        unique = {job['key']: job for jobs in arms.values() for job in jobs}
        cost_summary[phase] = {'logical': {arm: costs(phase, jobs) for arm, jobs in arms.items()},
                               'physical': costs(phase, unique.values())}
    path = HERE / 'predictions.json'
    save(path, {'schema': 'browsecomp_v75_frozen_predictions_v1', 'rows': rows, 'cost': cost_summary})
    lock = seal('predictions.lock.json', [HERE / 'score_inputs.lock.json', path, *phase_files('score')])
    print('predictions', sha(path), 'lock', sha(lock), flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'generate', 'score', 'verify'))
    parser.add_argument('--workers', type=int, default=8)
    args = parser.parse_args()
    if args.stage == 'prepare':
        prepare()
    elif args.stage == 'generate':
        verify('design.lock.json')
        plan = load(HERE / 'generation_plan.json')
        run('gen', plan, args.workers)
        require(all(job is not None for task in plan for job in task['gen'].values()), 'Missing registration')
        for task in plan:
            for job in task['gen'].values():
                outcome('gen', job)
        lock = seal('generation.lock.json', [HERE / 'design.lock.json', *phase_files('gen')])
        print('generation frozen', sha(lock), flush=True)
    elif args.stage == 'score':
        verify('design.lock.json')
        plan = scoring_plan()
        run('score', plan, args.workers)
        frozen_predictions(plan)
    else:
        for name in ('design.lock.json', 'generation.lock.json', 'score_inputs.lock.json', 'predictions.lock.json'):
            verify(name)
        frozen_predictions(load(HERE / 'scoring_plan.json'))


if __name__ == '__main__':
    main()
