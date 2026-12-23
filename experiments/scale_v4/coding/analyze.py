"""Offline post-lock verification, official test binding, paired analysis and attempt accounting."""
from collections import Counter
from pathlib import Path
import sys

from run_coding import (CORP, EXP, NEW, OLD, OLD_ARMS, P, REPO, RUN, V1,
                        from_lock, inherited_lock, key, load, native, planned,
                        put_copy, reg, save, sha, shared, verify, wire)

sys.path.insert(0, str(EXP / 'scale_v3_dev'))
from compare import evaluate
from paired_analysis import rates

ARMS = (*OLD_ARMS, NEW)
PHASES = ('gen', 'score')


def check_new_locks():
    for name in ('design', 'generation', 'evaluation_inputs', 'predictions'):
        verify(RUN / (name + '.lock.json'))
    for parent, child in [('generation', 'design'), ('evaluation_inputs', 'generation'),
                          ('predictions', 'evaluation_inputs')]:
        loc = RUN / (child + '.lock.json')
        assert load(RUN / (parent + '.lock.json'))['files'][str(loc.relative_to(REPO))] == sha(loc)
    assert len(load(RUN / 'predictions.json')['rows']) == 20


def references():
    # Deliberately call only the legacy offline checks. The upstream patch stays inert.
    check_new_locks()
    sys.path.insert(0, str(CORP))
    from fetch_official_results import load_plan, upstream_urls
    slots, old_rows = load_plan(V1, P['old_predictions_lock'])
    base = CORP / 'unsealed' / P['old_predictions_lock']
    source = base / 'results.json'
    doc = load(source)
    assert doc['prediction_lock_sha256'] == P['old_predictions_lock']
    entries = {(r['task'], r['query']): r for r in doc['records']}
    assert entries.keys() == slots.keys() and len(entries) == len(doc['records']) == 20
    audit = []
    source_files = [source, CORP / 'fetch_official_results.py', CORP / 'validation.json']
    for (task, q), record in sorted(entries.items()):
        slot = slots[task, q]
        prefix = upstream_urls(task, slot)
        folder = base / task / q
        result = dict(task=task, query=q, patch_manifest_sha256=slot['patch_sha256'],
                      upstream=prefix, state=record['state'], status=record['status'])
        if record['status'] == 'available':
            for name in ('patch.diff', 'report.json'):
                file = folder / name
                assert sha(file) == record[name]['sha256']
                assert file.stat().st_size == record[name]['bytes'] and prefix + name == record[name]['url']
                source_files.append(file)
            assert sha(folder / 'patch.diff') == slot['patch_sha256'] and record['exact_patch'] is True
            report = load(folder / 'report.json')
            resolved = report.get(task, report).get('resolved')
            assert isinstance(resolved, bool) and resolved == record['resolved']
            assert record['state'] == ('satisfied' if resolved else 'violated')
            result.update(resolved=resolved, report_sha256=sha(folder / 'report.json'),
                          patch_sha256=sha(folder / 'patch.diff'))
        else:
            assert record['state'] is None
            result.update(reason=record['reason'])
        audit.append(result)
    save(RUN / 'official_reference_audit.json', dict(source=str(source.relative_to(REPO)),
         source_sha256=sha(source), records=audit, new_prediction_lock=sha(RUN / 'predictions.lock.json')))
    return old_rows, entries, doc['arms'], source_files


def packets(old_rows, new_rows):
    """Bind all position-level predictions to raw, content-addressed receipts."""
    look = {(r['task'], r['query'], r['arm']): r for r in old_rows + new_rows}
    assert len(look) == len(old_rows + new_rows) == 100
    old_locks = {p: inherited_lock(p) for p in PHASES}
    old_index = {p: from_lock(OLD / (p + '_index.json'), old_locks[p]) for p in PHASES}
    new_index = {p: load(RUN / (p + '_index.json')) for p in PHASES}
    archive = RUN / 'inherited'
    copies = []
    priced = {}
    positions = []
    for phase in PHASES:
        for term in (phase + '_index.json', 'generation.lock.json' if phase == 'gen' else 'predictions.lock.json'):
            put_copy(archive / term, (OLD / term).read_bytes())
            copies.append(archive / term)
    for task in sorted(planned()):
        for arm in ARMS:
            inherited = arm != NEW
            root = OLD if inherited else RUN
            rules = None
            for phase in PHASES:
                handle = old_index[phase][task][arm] if inherited else new_index[phase][task]
                ident = (inherited, phase, handle)
                ipath, opath = [root / (phase + '_' + kind) / (handle + '.json')
                                for kind in ('inputs', 'outputs')]
                if inherited:
                    for file in (ipath, opath):
                        from_lock(file, old_locks[phase])
                inp, receipt = load(ipath), load(opath)
                assert key(inp) == receipt['packet_sha256'] == handle
                assert receipt['model_requested'] == native.MODEL and not receipt['tool_events']
                validator = native.checked_obj if inherited else shared.checked
                out = validator(receipt['raw'], phase, inp)
                assert out == receipt['output']
                if phase == 'gen':
                    rules = out['criteria']
                else:
                    assert inp['rubric'] == rules and inp['instruction'] == native.JUDGE
                    for judgment in out['judgments']:
                        stored = look[task, judgment['query'], arm]
                        assert all(stored[k] == v for k, v in judgment.items())
                if ident not in priced:
                    attempts = sorted((root / 'attempts' / phase / handle).glob('*.json'))
                    assert len(attempts) == receipt['attempt'] and 1 <= len(attempts) <= 2
                    assert [int(file.stem) for file in attempts] == list(range(1, len(attempts)+1))
                    jobs = [load(file) for file in attempts]
                    assert jobs[-1]['status'] == 'ok' and jobs[-1]['usage'] == receipt['usage']
                    assert all(j['status'] == 'failed' for j in jobs[:-1])
                    usage = Counter()
                    input_over = output_over = missing = tools = 0
                    errors = []
                    for j in jobs:
                        usage.update(j['usage'])
                        missing += not j['usage']
                        input_over += j['usage'].get('input_tokens', 0) > P['budget']['provider_input_token_audit_threshold']
                        output_over += j['usage'].get('output_tokens', 0) > P['budget']['provider_output_token_audit_threshold']
                        tools += len(j.get('tool_events', []))
                        if j['status'] != 'ok':
                            errors.append(j.get('error', 'unspecified error'))
                    words = [len(r['rule'].split()) for r in out['criteria']] if phase == 'gen' else []
                    priced[ident] = dict(phase=phase, input_hash=handle, inherited=inherited,
                                        usage=dict(usage), attempts=len(jobs), failures=len(jobs)-1,
                                        errors=errors, attempts_without_usage=missing, tool_events=tools,
                                        over_input_audit_threshold=input_over, over_output_audit_threshold=output_over,
                                        wire_bytes_per_attempt=len(wire(inp)), rubric_word_counts=words,
                                        over_120_word_rules=sum(n>120 for n in words))
                    if inherited:
                        for file in [ipath, opath, *attempts]:
                            dest = archive / file.relative_to(root)
                            put_copy(dest, file.read_bytes())
                            assert sha(file) == sha(dest)
                            copies.append(dest)
                positions.append(dict(task=task, arm=arm, **priced[ident]))
    return positions, list(priced.values()), copies


def aggregate(rows):
    count_fields = ('attempts','failures','attempts_without_usage','tool_events',
                    'over_input_audit_threshold','over_output_audit_threshold','over_120_word_rules')
    total = {k:sum(r[k] for r in rows) for k in count_fields}
    usage = Counter()
    for row in rows:
        usage.update(row['usage'])
    return dict(input_jobs=len(rows), usage=dict(usage),
                total_attempt_wire_bytes=sum(r['wire_bytes_per_attempt']*r['attempts'] for r in rows), **total)


def analyze():
    old, reference, legacy_counts, official_files = references()
    new = load(RUN / 'predictions.json')['rows']
    positions, physical, copies = packets(old, new)
    reg(RUN / 'inherited.lock.json', copies)
    save(RUN / 'costs.json', dict(per_task_arm_phase=positions, unique_physical_calls=physical,
         per_arm={a: {p:aggregate([r for r in positions if r['arm']==a and r['phase']==p])
                      for p in PHASES} for a in ARMS},
         physical_by_period={period:{p:aggregate([r for r in physical if r['phase']==p and r['inherited']==oldflag])
                                     for p in PHASES} for period,oldflag in [('new', False),('historical',True)]},
         pricing='Provider-reported input, cached-input, cache-write, output and reasoning token counters; subfields overlap. No per-request currency rate on login receipts. Arm allocation charges every logical position, physical unique inputs are separate. Reference join needs zero model calls.'))
    pred = {((r['task'],r['query'],r['endpoint']),r['arm']):r for r in old+new}
    refs = {(t,q,'function'):r['state'] for (t,q),r in reference.items()}
    assert set(pred) == {(k,a) for k in refs for a in ARMS}
    result = evaluate(pred, refs, ARMS, [(NEW,a) for a in OLD_ARMS], 'decision-boundary-coding')
    for arm, info in result['arms'].items():
        c = info['counts']
        info['pooled_rates'] = rates(c)
        if arm in OLD_ARMS:
            prior = legacy_counts[arm]
            fields = [('positives','official_failures'), ('nonviolations','official_successes'),
                      ('misses','missed_failures'), ('false_penalties','false_violations'),
                      ('known_reference_exact','matched'), ('predicted_unknown','abstentions')]
            assert all(c[ours] == prior[theirs] for ours, theirs in fields)
    tasks = result['arms'][NEW]['by_task'].values()
    result['denominators'] = dict(tasks_total=len(tasks), tasks_with_official_failures=sum(bool(x['positives']) for x in tasks),
                                  tasks_with_official_successes=sum(bool(x['nonviolations']) for x in tasks),
                                  unique_queries=len(refs), official_known=sum(v is not None for v in refs.values()))
    result['bindings'] = dict(candidate_prediction_lock=sha(RUN/'predictions.lock.json'),
                              baseline_prediction_lock=P['old_predictions_lock'],
                              official_audit=sha(RUN/'official_reference_audit.json'))
    result['limits'] = 'Previously studied development issues. Q1 and Q2 are separate historical executions that the grader saw together. All arms share the source-truncated evidence. Official resolved measures the archived submitted patch on the benchmark tests.'
    joined = [dict(task=t,query=q,endpoint=e,reference=refs[t,q,e],
                   arms={a:{f:pred[(t,q,e),a][f] for f in ('state','evidence','reason')} for a in ARMS})
              for t,q,e in sorted(refs)]
    save(RUN/'joined.json', {'rows':joined})
    save(RUN/'comparison.json', result)
    reg(RUN/'analysis.lock.json', [*official_files,Path(__file__).resolve(),V1/'paired_analysis.py',EXP/'scale_v3_dev/compare.py',
        *(RUN/x for x in ('predictions.lock.json','inherited.lock.json','costs.json','comparison.json','joined.json','official_reference_audit.json'))])
    verify(RUN/'inherited.lock.json')
    verify(RUN/'analysis.lock.json')
    print('Verified', len(refs), 'official reference slots;', len(pred), 'arm judgments')


if __name__ == '__main__':
    analyze()
