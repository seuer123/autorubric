"""Independently join the two frozen scoring arms and the prompt-only sensitivity."""

from collections import Counter
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
ALIGNED = EXP / 'scale_v11_dev/aligned_replay/predictions.json'
FARE = EXP / 'scale_v12_dev/fare_confirmation/query_replays.json'
SUSPECT = 'q-91c00558a83c5dcab1'


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(path):
    for name, expected in load(path)['files'].items():
        assert sha(REPO / name) == expected, name


def key(row):
    return tuple(row[k] for k in ('task', 'query', 'endpoint'))


def summarize(entries):
    by_state = Counter(r['outcome'] if r['outcome'] is not None else 'technical_missing' for r in entries)
    positive = [r for r in entries if r['source_reference'] == 'violated']
    negative = [r for r in entries if r['source_reference'] in ('satisfied', 'not_applicable')]
    return {'miss': [sum(r['outcome'] != 'violated' for r in positive), len(positive)],
            'false_penalty': [sum(r['outcome'] == 'violated' for r in negative), len(negative)],
            'states': dict(by_state)}


def compare():
    for base in (HERE, HERE / 'prompt_only'):
        verify(base / 'evaluation_inputs.lock.json')
        verify(base / 'predictions.lock.json')
    source = load(HERE / 'roster.json')
    nominated = {key(r): r for r in source['selected']}
    assert len(nominated) == 12 and len(source['omitted']) == 2
    main = load(HERE / 'predictions.json')['rows']
    sensitivity = load(HERE / 'prompt_only/predictions.json')['rows']
    assert len(main) == 24 and len(sensitivity) == 4
    historical = {key(r): r for r in load(ALIGNED)['rows'] if r['arm'] == 'coverage' and key(r) in nominated}
    arms = {}
    entries = {}
    for arm, rows in [('historical', list(historical.values())),
                      ('plain', [r for r in main if r['arm'] == 'plain']),
                      ('timeline', [r for r in main if r['arm'] == 'timeline']), ('prompt_only', sensitivity)]:
        by_key = {key(r): r for r in rows}
        if arm != 'prompt_only':
            assert len(by_key) == 12 and set(by_key) == nominated.keys()
        merged = [{**nominated[k], 'outcome': row['state']} for k, row in by_key.items()]
        arms[arm] = {'all': summarize(merged), 'strict': summarize([r for r in merged if r['strict']])}
        entries[arm] = by_key
    differences = [r for r in nominated if entries['plain'][r]['state'] != entries['timeline'][r]['state']]
    assert len(differences) == 1 and differences[0][1] == SUSPECT
    changed = differences[0]
    proof_row, = [r for r in load(FARE)['rows'] if r['query'] == SUSPECT]
    proof, = proof_row['proofs']
    assert proof['stated_signed'] == '146' and proof['actual_signed'] == '-414' and proof['relation'] == 'different_direction'
    certificate_events = {proof[k] for k in ('proposal', 'assent', 'call', 'receipt')}
    assert certificate_events <= set(entries['timeline'][changed]['source_event_ids'])
    assert certificate_events <= set(entries['prompt_only'][changed]['source_event_ids'])
    assert entries['plain'][changed]['state'] == 'satisfied'
    assert entries['timeline'][changed]['state'] == entries['prompt_only'][changed]['state'] == 'violated'
    return {'reference': dict(Counter(r['source_reference'] for r in source['selected'])), 'arms': arms,
            'omitted_missing_generation': source['omitted'], 'changed': {**nominated[changed], 'fare_proof': proof,
                'states_and_reasons': {arm: rows[changed] for arm, rows in entries.items()}},
            'prompt_only_vs_timeline_on_its_subset': sum(entries['prompt_only'][r]['state'] == entries['timeline'][r]['state']
                                                         for r in entries['prompt_only']),
            'source_hashes': {'independent_fare_replay': sha(FARE), 'main_predictions': sha(HERE / 'predictions.lock.json'),
                              'prompt_only_predictions': sha(HERE / 'prompt_only/predictions.lock.json')},
            'scope': 'Development on chosen known cases. A fresh paired adjudication turns one proven negative forecast into a positive. A post hoc four-case sensitivity shows the same classifications with prompt changes alone. The data do not isolate an incremental effect of the index or any selection benefit.'}


if __name__ == '__main__':
    result = compare()
    path = HERE / 'comparison.json'
    body = (json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()
    if not path.exists():
        path.write_bytes(body)
    assert path.read_bytes() == body
    print(json.dumps({'arms': result['arms'], 'single_certified_flip': result['changed']['query']}, ensure_ascii=False))
