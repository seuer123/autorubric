"""Offline scoring of frozen blind ratings. No generation or network access."""
from collections import defaultdict
from hashlib import sha256
import json
from select_pairs import ROOT, digest, read_csv, write_csv

PILOT = ROOT / 'private/pilot'
ARMS = ('direct', 'with_examples', 'with_rules')


def read(p):
    return json.loads(p.read_bytes())


def canonical_digest(row):
    return sha256(json.dumps(row, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                             allow_nan=False).encode('utf8')).hexdigest()


def main():
    assert digest(ROOT / 'direct.json') == 'ca437391dc7b2c3bcd14d132c84bd7ad6a2c4a8fe049b61c53e349687b33e323'
    assert digest(ROOT / 'rubrics.json') == '313cda256ca9700ca02324dff760fe975a7a999b94af88253f726be39e7031bf'
    assert digest(ROOT / 'with_rules.json') == 'd2021ad27f51e24e5aae17eb0557b5b01767e1a71470ea3fde76aaab7d1b6ab4'
    assert digest(ROOT / 'with_examples.json') == '39a1f6c595b6143566c20c193246eb9c3d9eab1244c6fabe5565078d62213847'
    votes = {arm: read(ROOT / (arm + '.json')) for arm in ARMS}
    rubrics = read(ROOT / 'rubrics.json')
    if (PILOT / 'outcomes.json').exists():
        labels = read(PILOT / 'outcomes.json')
        for qid, spec in labels.items():
            topic = spec['topic']
            query = read(PILOT / 'queries' / (qid + '.json'))
            support = read(PILOT / 'generation' / (topic + '.json'))
            assert canonical_digest(query) == spec['query_sha256'] and query['topic'] == topic
            assert canonical_digest(support) == spec['support_sha256']
            assert query['events'] not in support['examples'] and len(support['examples']) == 2
    else:
        assert digest(ROOT / 'pilot_results.csv') == 'b32d259f7e5aed3675c3ac9fb8bb12f333310e5be6fdfddc6320ce6270c328d5'
        labels = {r['qid']: dict(task=r['task_id'], passed=bool(int(r['target'])), topic=r['topic'],
                                   query_sha256=r['query_sha256'], support_sha256=r['support_sha256'])
                  for r in read_csv(ROOT / 'pilot_results.csv')}
    assert len(labels) == 10 and all(v.keys() == labels.keys() for v in votes.values())
    assert len(rubrics) == 5 and set(rubrics) == {x['topic'] for x in labels.values()}
    assert all(3 <= len(r) <= 6 for r in rubrics.values())
    approved = {r['task_id'] for r in read_csv(ROOT / 'audit_pairs.csv')}
    assert all(x['task'] in approved for x in labels.values())
    groups = defaultdict(list)
    records = []
    for key, spec in sorted(labels.items()):
        row = dict(qid=key, task_id=spec['task'], topic=spec['topic'], target=int(spec['passed']))
        for arm in ARMS:
            result = votes[arm][key]
            assert type(result['passed']) is bool and result['evidence'].strip()
            row[arm] = int(result['passed'])
        row.update(query_sha256=spec['query_sha256'], support_sha256=spec['support_sha256'])
        groups[spec['task']].append(row)
        records.append(row)
    assert len(groups) == 5 and all(sorted(r['target'] for r in g) == [0,1] for g in groups.values())
    summary = []
    for arm in ARMS:
        correct = [r for r in records if r['target']==r[arm]]
        tp = sum(x['target'] for x in correct)
        summary.append(dict(arm=arm, n=len(records), correct=len(correct), tp=tp, tn=len(correct)-tp,
                            both_correct=sum(all(r['target']==r[arm] for r in g) for g in groups.values()),
                            differs_from_direct=sum(r[arm]!=r['direct'] for r in records)))
    write_csv(ROOT / 'pilot_results.csv', records)
    write_csv(ROOT / 'pilot_summary.csv', summary)
    print(summary)


if __name__ == '__main__':
    main()
