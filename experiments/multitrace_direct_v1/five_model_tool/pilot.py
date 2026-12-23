"""Run a fixed five-history generation comparison on the ten exposed report-development cases."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

from prepare import EXP, HERE, V68, prior, validate_sources

sys.path.insert(0, str(EXP / 'scale_v69_dev/delivery_rubric'))
import study as engine
from shared import PROTOCOL, project_role


RUN = HERE / 'pilot'
engine.HERE = RUN
ARMS = engine.ARMS = ('direct', 'direct_history', 'rubric')
GEN = engine.BASE.replace('these two histories', 'these five histories')
SCORE = engine.SCORE.replace('under its frozen R rule', 'using the evaluation material') + (
    ' A supplied task-specific rule aids interpretation; history examples may clarify relevant conditions.'
    ' Evidence supporting the actual current judgment must come from the current execution and original task authority.'
)
PROTOCOL['common_projection'].update(history_bytes=20_000, evaluation_bytes=55_000)


def sources(root):
    path = root / 'manifest.json'
    return { (r['task'], r['slot']): r for r in prior.read(path)['rows'] if r['status'] == 'ready' }


def compact(task, slot, lane, expected):
    native = prior.read_public_role(lane, task, slot)
    identity = prior.bindings(native)
    if (native['source_sha256'] != expected['source_sha256'] or
            identity['first_user_sha256'] != expected['first_user_sha256'] or
            prior.scope_status(native, task['service_names'])[0] != 'ready'):
        raise ValueError('Reprojection could not be tied to the accepted source')
    return project_role(native, lane)


def prepare():
    validate_sources()
    registry = HERE / 'registry.json'
    if prior.digest(registry) != prior.read(HERE / 'intake.lock.json')['sha256']:
        raise ValueError('Intake registry changed')
    roots = {lane: (V68 / lane, HERE / lane) for lane in ('support', 'query')}
    verified = {lane: {key: row for root in directories for key, row in sources(root).items()}
                for lane, directories in roots.items()}
    prior.SLOTS['support'] = ('S1', 'S2', 'S3', 'S4', 'S5')
    tasks = prior.read(registry)['rows']
    jobs = [(task, slot, 'support', verified['support'][task['task'], slot]) for task in tasks for slot in prior.SLOTS['support']]
    jobs += [(task, 'Q1', 'query', verified['query'][task['task'], 'Q1']) for task in tasks]
    with ThreadPoolExecutor(max_workers=8) as pool:
        pending = [pool.submit(compact, *job) for job in jobs]
        views = {(task['task'], slot): result.result() for (task, slot, _, _), result in zip(jobs, pending, strict=True)}
    plans, dependencies = [], []
    for task in tasks:
        label = task['task']
        hist = [{'name': f'example_{i}', 'history': views[label, f'S{i}']} for i in range(1, 6)]
        query_path = RUN / 'query' / f'{label}.json'
        gaps = {'query': views[label, 'Q1']}
        engine.save(query_path, gaps)
        deps = RUN / 'history' / f'{label}.json'
        engine.save(deps, hist)
        dependencies.extend((query_path, deps))
        gen = {**dict.fromkeys(ARMS), 'rubric': engine.put('gen', {'instruction': GEN, 'support': hist})}
        plans.append({'task': label, 'gen': gen})
    plan_path = RUN / 'generation_plan.json'
    engine.save(plan_path, plans)
    engine.lock(RUN / 'design.lock.json', [Path(__file__), HERE / 'pilot_protocol.md', registry,
                HERE / 'intake.lock.json', Path(engine.__file__), *dependencies, plan_path,
                *engine.material_files('gen'), *(p / 'material.lock.json' for d in roots.values() for p in d)])
    print('Staged', len(tasks), 'cases, histories 20 kB each and Query 55 kB.', flush=True)


def run():
    engine.verify(RUN / 'design.lock.json')
    plan = engine.load(RUN / 'generation_plan.json')
    engine.run('gen', plan)
    gen_lock = RUN / 'generation.lock.json'
    engine.lock(gen_lock, [RUN / 'design.lock.json', *engine.material_files('gen')])
    for row in plan:
        task = row['task']
        context = {'instruction': SCORE, **engine.load(RUN / 'query' / f'{task}.json')}
        rule = engine.result('gen', row['gen']['rubric'])
        row['score'] = {'direct': engine.put('score', context),
                        'direct_history': engine.put('score', {**context, 'support': engine.load(RUN / 'history' / f'{task}.json')}),
                        'rubric': engine.put('score', {**context, **rule}) if rule else None}
    plan_path = RUN / 'score_plan.json'
    engine.save(plan_path, plan)
    input_lock = RUN / 'score_inputs.lock.json'
    engine.lock(input_lock, [gen_lock, plan_path, *engine.material_files('score')])
    engine.run('score', plan)
    predictions = [{'task': r['task'], 'predictions': {a: engine.result('score', r['score'][a]) for a in ARMS}} for r in plan]
    costs = {phase: {arm: engine.usage(phase, [r[phase][arm] for r in plan if r[phase][arm]]) for arm in ARMS}
             for phase in ('gen', 'score')}
    path = RUN / 'predictions.json'
    engine.save(path, {'rows': predictions, 'cost': costs})
    engine.lock(RUN / 'predictions.lock.json', [input_lock, path, *engine.material_files('score')])
    print('Sealed without reference values', {a: dict(Counter((r['predictions'][a] or {}).get('state', 'missing') for r in predictions)) for a in ARMS}, flush=True)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('phase', choices=('prepare', 'run'))
    args = cli.parse_args()
    (prepare if args.phase == 'prepare' else run)()
