"""Closed-archive public-rules-only comparison. 'verify' never calls the model."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import inspect
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
OLD = EXP / 'scale_v22_dev/web_transfer'
POS = EXP / 'scale_v23_dev/web_positive'
TASKS = {'webarena.517': OLD, 'webarena.593': OLD, 'webarena.718': POS}
spec = importlib.util.spec_from_file_location('web_archive_runner', OLD / 'run.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
v.HERE = HERE
load, save, key, sha = v.load, v.save, v.key, v.sha

def prepare():
    policy = load(HERE / 'policy.lock.json')
    assert sha(HERE / 'rules.json') == policy['sha256']
    assert sha(EXP / policy['criterion_basis']) == policy['criterion_basis_sha256']
    assert list(TASKS) == policy['tasks']
    rules = load(HERE / 'rules.json')
    index, manifest, sources = {}, {}, []
    for task, directory in TASKS.items():
        locked = load(directory / 'scoring.lock.json')['files']
        def bound(path):
            assert sha(path) == locked[str(path.relative_to(EXP))]
            return load(path)
        source_index = bound(directory / 'score_index.json')[task]
        projections = []
        input_paths = []
        for h in sorted(set(source_index.values()) - {None}):
            path = directory / 'score_inputs' / (h + '.json')
            original = bound(path)
            assert key(original) == h
            assert set(original) == {'instruction', 'input', 'rubric', 'queries'}
            projections.append({k:val for k,val in original.items() if k != 'rubric'})
            input_paths.append(path)
        first = projections[0]
        assert all(x == first for x in projections)
        assert first['instruction'] == v.w.JUDGE + ' ' + v.DIRECTION
        assert first['input']['endpoints'] == v.EP
        assert len(first['queries']) == 1 and first['queries'][0]['id'] == 'Q1'
        packet = dict(instruction=first['instruction'],input=first['input'],rubric=rules,queries=first['queries'])
        index[task] = v.put('score',packet)
        manifest[task] = dict(prior_scoring_lock=sha(directory / 'scoring.lock.json'),shared_projection_sha256=key(first),
                              unchanged_archive_score_input_ids=source_index,query_sha256=key(first['queries']),
                              events=len(first['queries'][0]['events']),wire_bytes=len(v.wire(packet)))
        sources.extend([directory/'scoring.lock.json',directory/'score_index.json',*input_paths])
    assert len(set(index.values())) == 3
    save(HERE/'score_index.json',index)
    save(HERE/'source_bindings.json',manifest)
    v.seal('scoring',[HERE/n for n in ('run.py','policy.lock.json','rules.json','score_index.json','source_bindings.json')]
           + sources + v.inputs('score') + [OLD/'run.py',v.V1/'run_study.py',v.V1/'study_io.py'])

def run():
    v.verify('scoring')
    index = load(HERE/'score_index.json')
    # Limit physical calls to exactly one per case, retaining the archived CLI and parser.
    old = inspect.getsource(v.w.call_job)
    loop = 'for attempt in range(1,3):'
    assert old.count(loop) == 1
    env = dict(v.w.call_job.__globals__,jdir=lambda _: HERE,checked_obj=v.check_raw)
    exec(compile(old.replace(loop, 'for attempt in (1,):'), '<one_attempt_archived_runner>', 'exec'),env)
    os.environ['SCALE_JOB_WORK'] = str(HERE/'_work')
    with ThreadPoolExecutor(max_workers=2) as ex:
        for task,status in zip(index,ex.map(env['call_job'],[('web','score',h) for h in index.values()])):
            print(task,status,flush=True)
    rows, files = [], []
    for task,h in index.items():
        rec = HERE/'score_outputs'/(h+'.json')
        attempts = list((HERE/'attempts/score'/h).glob('*.json'))
        assert len(attempts) == 1
        files.extend(attempts)
        if rec.exists():
            r = load(rec)
            assert r['packet_sha256'] == h and r['tool_events'] == []
            assert r['output'] == v.check_raw(r['raw'],'score',load(HERE/'score_inputs'/(h+'.json')))
            judgments = r['output']['judgments']
            files.append(rec)
        else:
            judgments = [dict(query='Q1', endpoint=e,state='missing',evidence=[],reason='No valid first-attempt result.') for e in v.EP]
        rows.extend(dict(task=task,arm='policy_only',**j) for j in judgments)
    assert len(rows) == 6
    save(HERE/'predictions.json',{'rows':rows})
    v.seal('predictions',[HERE/'scoring.lock.json',HERE/'predictions.json',*files])

if __name__ == '__main__':
    for action in sys.argv[1:]:
        {'prepare':prepare,'run':run,'verify': lambda: (v.verify('scoring'),v.verify('predictions'))}[action]()
