"""Post hoc support-set coverage. Never provide labels or test logs to inference."""
from collections import defaultdict, Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json, tempfile
from threading import Lock
import django_eval as dj
import retry_tests
from prepare import ROOT, P, R, read, table, write, save, sha

OUT = P / 'support_tests'
lock = Lock()
# Earlier cache used identical classification on the first two passes.
PRIOR = 'd943a6a3fdc03a43fcf7082007716fc7b2fdd020ceab8eba120675b29ccd56d6'
VERSION = sha(''.join(Path(x).read_text() for x in [__file__, dj.__file__, retry_tests.__file__]))


def hits(log):
    out = defaultdict(set)
    for line in log.read_text(errors='replace').splitlines():
        if '@@RESULT' not in line:
            continue
        try:
            kind, names = json.loads(line.split('@@RESULT', 1)[1])
        except ValueError:
            continue
        for name in names:
            out[name].add(kind)
    return out


def ok(results):
    return results == {'addSuccess'}


def failed(results):
    return bool(results & {'addFailure', 'addError'})


def classify(model, targets, checks):
    good = sum(ok(model[x]) for x in targets)
    broken = sum(failed(model[x]) for x in checks)
    if any(failed(model[x]) for x in targets):
        status, reason = 'fail', 'target_failure'
    elif good != len(targets):
        status, reason = 'unknown', 'candidate_missing'
    elif broken:
        status, reason = 'fail', 'regression'
    elif any(not ok(model[x]) for x in checks):
        status, reason = 'unknown', 'missing_control'
    else:
        status, reason = 'pass', 'tested'
    return dict(status=status, reason=reason, model_hits=good, regressions=broken)


def task(inputs):
    job, ref = inputs
    key = job['task']
    folder = OUT / key
    dest = folder / 'status.json'
    proof = P / 'resolved_final' / key / 'result.json'
    refstatus = read(proof)
    repeat = refstatus['used_retry']
    repaired = refstatus['used_repair']
    if dest.exists():
        cached = read(dest)
        if cached['version'] == VERSION or (cached['version'] == PRIOR and not repaired):
            return cached['rows']
    controls_available = refstatus['status'] != 'unknown'
    if controls_available:
        source = P / ('resolved' if repaired else 'retry' if repeat else 'functional') / key
        targets = ref['FAIL_TO_PASS']
        base, gold = [hits(source / (name + '.log')) for name in ['base', 'gold']]
        checks = [x for x in ref['PASS_TO_PASS'] if ok(base[x]) and ok(gold[x])]
        assert all(ok(gold[x]) for x in targets)
        assert sum(failed(base[x]) for x in targets) == refstatus['base_fails'] > 0
        assert len(checks) == refstatus['controls']
    folder.mkdir(parents=True, exist_ok=True)
    rows, seen = [], {}
    for k in sorted(set((job['A'] + '|' + job['B']).split('|'))):
        obj = read(R / (k + '.json'))
        assert obj['job']['role'] == 'support' and obj['job']['task_id'] == key
        patch = obj['artifacts']['model_patch']
        fingerprint = sha(patch)
        stat = dict(status='unknown', reason='no_reference', model_hits='', regressions='')
        if not controls_available:
            pass
        elif not patch.strip():
            stat = dict(classify(base, targets, checks), reason='no_change')
        elif '[MASK_' in patch:
            stat.update(reason='masked_patch')
        elif fingerprint in seen:
            stat = seen[fingerprint]
        else:
            # Start from an independent archive for each distinct candidate.
            with tempfile.TemporaryDirectory(dir=P / 'build') as temp:
                tree = dj.setup(Path(temp), ref)
                if repeat or repaired:
                    # retry_tests.resolve reads the path of the current test module.
                    # Avoid shared state across workers by protecting just this lookup.
                    with lock:
                        retry_tests.tree = tree
                        names = retry_tests.resolve(ref)
                else:
                    names = dj.modules(ref)
                if dj.apply(tree, patch, scope='django/**'):
                    model, rc = dj.run(tree, names, folder / (fingerprint + '.log'))
                    stat = classify(model, targets, checks)
                else:
                    stat.update(reason='apply_candidate')
            seen[fingerprint] = stat
        rows.append(dict(task=key, job=k, nonempty=int(bool(patch.strip())), used_retry=repeat,
                         patch_sha=fingerprint, **stat))
    assert len(rows) == 9
    save(dest, dict(version=VERSION, rows=rows))
    print(key, len(seen), Counter(x['status'] for x in rows), flush=True)
    return rows


def main():
    refs = {r['instance_id']: r for r in map(json.loads, dj.REF.open())}
    jobs = [j for j in table(ROOT / 'plan.csv') if j['split'] == 'coding']
    # Partition workers by interpreter. Never switch the global environment in flight.
    rows = []
    for is_retry in (0, 1):
        dj.ENV = P / ('dj39' if is_retry else 'dj')
        batch = [(j, refs[j['task']]) for j in jobs
                 if read(P/'resolved_final'/j['task']/'result.json')['used_retry'] == is_retry]
        with ThreadPoolExecutor(2) as pool:
            for group in pool.map(task, batch):
                rows.extend(group)
    assert len(rows) == len({r['job'] for r in rows}) == 756
    write(ROOT / 'support_tests.csv', sorted(rows, key=lambda r:r['job']))
    print(Counter(r['reason'] for r in rows))


if __name__ == '__main__':
    main()
