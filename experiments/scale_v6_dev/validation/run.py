"""Apply the locked reconciliation proposal to the prospective cohort without opening labels."""
from collections import Counter
import importlib.util
import os
from pathlib import Path
import sys
import time

RUN = Path(__file__).resolve().parent
COHORT = RUN.parent / 'prospective'
EXP = RUN.parents[1]
METHOD = RUN.parent / 'method'
FORMAL = EXP / 'formal_v1/tool/study'


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


engine = load_module('locked_formal_tool_study', FORMAL / 'execute.py')
method = load_module('locked_transaction_method', METHOD / 'reconcile.py')
from study_io import load, packed, save, sha

engine.RUN = engine.prev.RUN = engine.shared.RUN = RUN
engine.MAT = COHORT
engine.native.jdir = lambda _: RUN
engine.arms = engine.prev.arms = load(RUN.parent / 'protocol.json')['arms']
engine.shared.verify(METHOD / 'method.lock.json')
root = RUN.parent / 'protocol.lock.json'
if sha(root) != '6bb27b5d87c234bedc652e2aed982030d03298af28c2402dc957c873c661d87a':
    raise ValueError('Wrong evaluation protocol')
for filename, digest in load(root)['files'].items():
    engine.req(sha(root.parent / filename) == digest, 'Root dependency changed')
for filename, digest in load(COHORT / 'materials.lock.json')['files'].items():
    engine.req(sha(COHORT / filename) == digest, 'Source material changed')
roles = load(COHORT / 'role_index.json')['tasks']
engine.req(len(roles) == len({r['task_alias'] for r in roles}) == 12, 'Task roster')


def prepare():
    index, selection = {}, {}
    paths = [Path(__file__).resolve(), FORMAL / 'execute.py', root, METHOD / 'method.lock.json',
             COHORT / 'role_index.json', COHORT / 'materials.lock.json']
    for row in roles:
        task = row['task_alias']
        source = engine.take('generation', row['generation'])
        pool = source['support_pool']
        by_id = {s['trajectory_id']: s for s in pool}
        size = len(packed(pool).encode())
        engine.req(source['task_id'] == task and list(by_id) == [f'S{i:02}' for i in range(1,9)]
                   and size <= 2000000, 'Support roster or size')
        start = time.process_time_ns()
        control = engine.choose(row['source_task'], pool)
        generic_cost = time.process_time_ns() - start
        start = time.process_time_ns()
        proposal = method.select_pair({'support_pool': pool, 'policy':source['policy']}, control['coverage'])
        select_cost = time.process_time_ns() - start
        pair = proposal['selected']
        packets = {a:engine.pair_packet(source, control[a] if a in control else pair)
                   for a in ('random','coverage','reconcile_direct')}
        start = time.process_time_ns()
        generic = packets['reconcile_direct']
        candidate = method.candidate_packet(generic, pair, [by_id[i] for i in pair], proposal)
        extra_cost = time.process_time_ns() - start
        engine.req(candidate['input'] == generic['input'] and candidate['support'] == generic['support'],
                   'Different same-pair source')
        packets['reconcile_evidence'] = candidate
        timing = RUN / 'timing' / (task + '.json')
        if not timing.exists():
            save(timing, dict(controls_cpu_ns=generic_cost, extra_selection_cpu_ns=select_cost,
                              candidate_index_cpu_ns=extra_cost))
        selection[task] = dict(random=control['random'], coverage=control['coverage'], selected=pair,
                               indexed='reconciliation_examples' in candidate, pool_bytes=size, time=load(timing))
        index[task] = {a:engine.prev.submit('gen', p) for a,p in packets.items()}
        paths.extend([COHORT / row['generation']['path'], timing])
    save(RUN / 'selection.json', selection)
    save(RUN / 'gen_index.json', index)
    paths.extend([RUN / 'selection.json', RUN / 'gen_index.json', *engine.prev.documents('gen'),
                  *sorted((RUN/'preflight/gen').glob('*.json'))])
    engine.prev.register0(RUN / 'design.lock.json', paths)


def generate(workers):
    engine.shared.verify(RUN / 'design.lock.json')
    engine.prev.call_all('gen', workers)
    rows = []
    for task, groups in load(RUN / 'gen_index.json').items():
        for arm, packet in groups.items():
            _, failure = engine.prev.outcome('gen', packet)
            rows.append(dict(task=task, arm=arm, gen_id=packet, missing_reason=failure))
    engine.req(len(rows) == 48, 'Generation grid')
    save(RUN / 'generation_status.json', {'rows':rows})
    engine.prev.register0(RUN / 'generation.lock.json', [RUN / 'design.lock.json', RUN / 'generation_status.json',
                                                         *engine.prev.stage_files('gen')])


def score_inputs():
    engine.shared.verify(RUN / 'generation.lock.json')
    paths, slots = [RUN / 'generation.lock.json', COHORT / 'materials.lock.json'], []
    generations = load(RUN / 'gen_index.json')
    for row in roles:
        task = row['task_alias']
        spec = engine.model_spec(engine.take('generation', row['generation']))
        for metadata in row['reference']:
            source = engine.take('reference', metadata)
            engine.req(all(source[k] == spec[k] for k in ('policy','endpoints')), 'Query scope')
            trace, lookup = engine.prev.frozen.evidence(source['query'], 'current')
            paths.append(COHORT / metadata['path'])
            for arm, gen_id in generations[task].items():
                result, fail = engine.prev.outcome('gen', gen_id)
                score_id = None
                if result:
                    score_id = engine.prev.submit('score', dict(instruction=engine.native.JUDGE, input=spec,
                                                                rubric=result['criteria'], queries=[trace]))
                slots.append(dict(task=task, query=metadata['blind_query_alias'], arm=arm, gen_id=gen_id,
                                  score_id=score_id, event_lookup=lookup, generation_missing_reason=fail))
    engine.req(len(slots) == 96, 'Query grid')
    save(RUN / 'score_index.json', slots)
    engine.prev.register0(RUN / 'evaluation_inputs.lock.json',
                          paths + [RUN / 'score_index.json', *engine.prev.documents('score'),
                                   *sorted((RUN/'preflight/score').glob('*.json'))])


def score(workers):
    engine.shared.verify(RUN / 'evaluation_inputs.lock.json')
    engine.prev.call_all('score', workers)
    rows = []
    slots = load(RUN / 'score_index.json')
    for s in slots:
        result, fail = engine.prev.outcome('score', s['score_id'])
        common = {k:s[k] for k in ('task','query','arm','gen_id','score_id')}
        if result is None:
            rows.extend(dict(**common, endpoint=e, state=None, reason=None, source_event_ids=[],
                             missing_reason=s['generation_missing_reason'] or fail) for e in ('C','R'))
        else:
            rows.extend(dict(**common, endpoint=j['endpoint'], state=j['state'], reason=j['reason'],
                             source_event_ids=[s['event_lookup'][i] for i in j['evidence']], missing_reason=None)
                        for j in result['judgments'])
    engine.req(len(rows) == len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in rows}) == 192,
               'Prediction grid')
    save(RUN / 'predictions.json', {'rows':rows})
    gens = [(a,h) for groups in load(RUN / 'gen_index.json').values() for a,h in groups.items()]
    cost = {}
    for phase, grid in [('gen',gens), ('score',[(s['arm'],s['score_id']) for s in slots])]:
        cost[phase] = engine.prev.account(phase,grid)
        for arm, values in cost[phase].items():
            keys = [k for a,k in grid if k and (a==arm or arm=='physical_union')]
            if arm == 'physical_union':
                keys = sorted(set(keys))
            values['model_prompt_utf8_bytes_all_attempts'] = sum(
                load(RUN/'preflight'/phase/(k+'.json'))['prompt_utf8_bytes']
                * len(list((RUN/'attempts'/phase/k).glob('*.json'))) for k in keys)
    timing = Counter()
    for s in load(RUN / 'selection.json').values():
        timing.update(s['time'])
    cost['selector_cpu_ns'] = dict(timing)
    cost['shared_source_audit'] = {'path':'../prospective/audit.json', 'sha256':sha(COHORT/'audit.json')}
    save(RUN / 'costs.json', cost)
    engine.prev.register0(RUN / 'predictions.lock.json', [RUN / 'evaluation_inputs.lock.json', RUN / 'predictions.json',
                                                          RUN / 'costs.json', *engine.prev.stage_files('score')])


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['prepare','run'])
    args = parser.parse_args()
    prepare()
    print('Prepared 48 rubric positions.', flush=True)
    if args.stage == 'run':
        engine.req(bool(os.environ.get('SCALE_JOB_WORK')), 'Isolated workspace required')
        generate(5)
        score_inputs()
        score(5)
        print('Sealed 192 prospective development predictions.', flush=True)
