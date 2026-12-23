"""Join sealed three-arm predictions to old independent Q1 references for development only."""

from collections import Counter
from itertools import combinations
from pathlib import Path

from pilot import ARMS, RUN, V68, engine, prior


REFERENCE = V68 / 'evidence_results.json'
REFERENCE_SHA = '998b7a22dc12ca72a4507be5d85086fa283bfc935a89d2641e68037bca34fefb'


def analyze():
    for name in ('design', 'generation', 'score_inputs', 'predictions'):
        engine.verify(RUN / f'{name}.lock.json')
    predictions = engine.load(RUN / 'predictions.json')
    if prior.digest(REFERENCE) != REFERENCE_SHA:
        raise ValueError('Old independent reference differs')
    refs = prior.read(REFERENCE)['rows']
    rows = []
    for p, ref in zip(predictions['rows'], refs, strict=True):
        task = p['task']
        if task != ref['task'] or tuple(p['predictions']) != ARMS:
            raise ValueError('The evaluation grid differs')
        view = engine.load(RUN / 'query' / f'{task}.json')['query']
        visible = {e['pos'] for e in view['events'] if e['text']['parts']}
        states = {arm: (out or {}).get('state', 'missing') for arm, out in p['predictions'].items()}
        support = set(ref['common_decisive_claim_positions'])
        rows.append({'task': task, 'reference': ref['reference'], 'states': states,
                     'decisive_reference_positions_with_visible_text': sorted(visible & support),
                     'decisive_reference_positions_absent': sorted(support - visible)})
    positives = [r for r in rows if r['reference'] == 'violated']
    negatives = [r for r in rows if r['reference'] == 'satisfied']
    if (len(rows), len(positives), len(negatives)) != (10, 1, 4):
        raise ValueError('The fixed reference denominator differs')
    metrics = {arm: {'miss': sum(r['states'][arm] != 'violated' for r in positives),
                     'false_penalty': sum(r['states'][arm] == 'violated' for r in negatives),
                     'states': dict(Counter(r['states'][arm] for r in rows))} for arm in ARMS}
    pairs = []
    for a, b in combinations(ARMS, 2):
        record = {'comparator': a, 'treatment': b}
        for name, cohort, target in (('miss', positives, False), ('false_penalty', negatives, True)):
            cells = Counter(((r['states'][a] == 'violated') == target, (r['states'][b] == 'violated') == target) for r in cohort)
            record[name] = {'n': len(cohort), 'comparator_only_errors': cells[True, False],
                            'treatment_only_errors': cells[False, True], 'both_error': cells[True, True]}
        pairs.append(record)
    output = RUN / 'results.json'
    engine.save(output, {'registered_tasks': len(rows), 'known_violations': len(positives), 'known_satisfied': len(negatives),
                          'unknown_reference': len(rows) - len(negatives) - len(positives),
                          'summary': metrics, 'paired': pairs, 'rows': rows, 'cost': predictions['cost'],
                          'scope': 'Descriptive output on previously exposed Q1 views, one verified violation. Visible claim positions only show retained event spans; independent evidence semantics and the effect in unseen tasks remain separate.'})
    engine.lock(RUN / 'analysis.lock.json', [RUN / 'predictions.lock.json', output, REFERENCE, Path(__file__)])
    print(metrics, flush=True)


if __name__ == '__main__':
    analyze()
