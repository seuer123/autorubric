"""Post hoc prompt-only sensitivity on the one certified flip and three fixed controls."""

import importlib.util
from pathlib import Path
import sys

spec = importlib.util.spec_from_file_location('timeline_study', Path(__file__).with_name('run.py'))
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


PARENT = pilot.HERE
HERE = PARENT / 'prompt_only'
lib = pilot.lib
engine = pilot.engine
lib.RUN = lib.shared.RUN = engine.RUN = HERE
lib.wk.jdir = lambda _: HERE
lib.ARMS = engine.arms = ['prompt_only']


def prepare():
    lib.shared.verify(PARENT / 'predictions.lock.json')
    targets = ('q-91c00558a83c5dcab1', 'q-ec60d6a7ac902fd62a', 'q-7c9b4e4860efcac47f', 'q-143934f34987733938')
    roster = {r['query']: r for r in pilot.load(PARENT / 'requests.json') if r['arm'] == 'plain'}
    rows = []
    paths = []
    instruction = pilot.SUPPLEMENT.split(' Use original event contents, ', 1)
    assert len(instruction) == 2
    supplement = 'Use original event contents, ' + instruction[1]
    for target in targets:
        role = roster[target]
        source = PARENT / 'score_inputs' / (role['packet'] + '.json')
        packet = pilot.load(source)
        assert pilot.key(packet) == source.stem and 'timeline_index' not in packet
        treatment = {**packet, 'instruction': packet['instruction'] + ' ' + supplement}
        call = lib.makejob('score', treatment, [])
        rows.append({**role, 'arm': 'prompt_only', 'plain_packet': role['packet'], 'packet': call})
        paths.append(source)
    pilot.save(HERE / 'requests.json', rows)
    lib.lock('evaluation_inputs', [Path(__file__), PARENT / 'predictions.lock.json', HERE / 'requests.json'] + paths + lib.prepped('score'))


def score():
    lib.verify('evaluation_inputs')
    slots = pilot.load(HERE / 'requests.json')
    engine.call_all('score', 2)
    rows = []
    for r in slots:
        result, reason = engine.outcome('score', r['packet'])
        result = next(x for x in result['judgments'] if x['endpoint'] == r['endpoint']) if result else None
        rows.append({k: r[k] for k in ('task', 'query', 'arm', 'endpoint', 'packet')} |
                    {'state': result['state'] if result else None, 'missing_reason': reason,
                     'source_event_ids': [r['event_lookup'][i] for i in result['evidence']] if result else [],
                     'reason': result['reason'] if result else None})
    pilot.save(HERE / 'predictions.json', {'rows': rows})
    pilot.save(HERE / 'costs.json', lib.account('score', [(s['arm'], s['packet']) for s in slots]))
    lib.lock('predictions', [HERE / 'evaluation_inputs.lock.json', HERE / 'predictions.json', HERE / 'costs.json'] + engine.stage_files('score'))


if __name__ == '__main__':
    if sys.argv[1:] == ['prepare']:
        prepare()
    elif sys.argv[1:] == ['run']:
        score()
    else:
        raise SystemExit('Choose prepare or run')
