"""Prepare disjoint private inputs. Raters do not access this script or the join."""
from historical import ROOT, OUT, protocol, tau
from pathlib import Path
import json
import sys


def blinded(model_record):
    events = []
    for e in model_record['events']:
        if e['role'] == 'user':
            e = dict(e, content=e['content'].replace('###STOP###', '').strip())
            if not e['content']:
                continue
        events.append(e)
    return events


def save(name, data):
    path = ROOT / 'private' / 'pilot' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    return protocol.digest(data)


def prepare(source):
    query, supports, key = {}, {}, {}
    files = sorted(f for f in OUT.glob('tau-*.json') if not f.stem.endswith('.support'))
    assert len(files) == 5
    for path in files:
        t = path.stem
        topic = 'C' + protocol.digest([t, 14])[:5]
        q = protocol.read(path)
        s = protocol.read(OUT / (t + '.support.json'))
        group = [q['positive'], q['negative'], *s]
        assert len({i['archive_record_sha256'] for i in group}) == 4
        assert len({protocol.digest(blinded(i)) for i in group}) == 4
        domain = t.split('-')[1]
        policy = tau._load(tau._source({'source_dir': source}), domain)[0]
        save('policies/' + domain + '.txt.json', policy)
        supports[topic] = dict(domain=domain, examples=[blinded(i) for i in s])
        for row in group[:2]:
            alias = 'Q' + protocol.digest([20261214, topic, row['model'], row['trial']])[:8]
            query[alias] = dict(topic=topic, domain=domain, events=blinded(row))
            key[alias] = dict(task=t, passed=row['passed'], topic=topic,
                              query_sha256=protocol.digest(query[alias]),
                              support_sha256=protocol.digest(supports[topic]))
    assert len(query) == 10 and len(supports) == 5
    save('outcomes.json', key)
    for k, row in query.items():
        save('queries/' + k + '.json',row)
    for topic, item in supports.items():
        save('generation/' + topic + '.json',item)
    print(sorted(query), sorted(supports))


if __name__ == '__main__':
    prepare(Path(sys.argv[1]))
