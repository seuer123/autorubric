"""Import the ordered public τ panel pairs from pack_pairs.py --domain tau offline.

Run python3 -B ingest_tau.py /path/to/paired-tau-164.tar.gz in this directory.
Only give generation/ to rubric writers. Keep queries/ separate and reserve
provenance.json for auditing. Blinding removes run metadata, not customer data.
No task sources, outcome tables, model calls or archive extraction are needed.
"""
import argparse
from collections import defaultdict
import csv
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / 'local_14770_20261213/source/results'
OUTPUT = ROOT / 'private/local_tau'
PANELS = {'multi': 'multi', 'repeats': 'q35_35b'}
METHODS = ('longest', 'distance', 'limited_distance')
INDEX_SHA = 'f576d32be0efb5f03e47e3fc7147adf258267a1a511d188af9454dc72c78d2eb'
JOBS_SHA = '12ae1bb6db5800d0be69726892e168e18ae7b236ebdc1507638b03faa11718d2'
PAIRS_SHA = '837b8d07674ec3df5ba3bff303d6ed40b3ab41feeea95ca022f3e42325e0f2c7'


def checked_csv(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f'Changed input {path.name}')
    return csv.DictReader(io.StringIO(data.decode('utf8')))


def inputs():
    rows = [r for r in checked_csv(SOURCE / 'comparison/matched.csv', INDEX_SHA)
            if r['domain'] == 'tau']
    if len(rows) != 164 or len({r['task_id'] for r in rows}) != 164:
        raise ValueError('Expected exactly 164 matched tasks')
    jobs = defaultdict(dict)
    for j in checked_csv(SOURCE / 'detail/local_jobs.csv', JOBS_SHA):
        if j['task_id'].startswith('tau-'):
            jobs[j['task_id']][j['id']] = j
    choices = {(c['task_id'], c['pool'], c['method']): c
               for c in checked_csv(ROOT / 'selected.csv', PAIRS_SHA)}
    return rows, jobs, choices


def read_panel(archive, row, pool, jobs):
    name = row[pool + '_path']
    member = archive.next()
    if (member is None or member.name != name or member.type != tarfile.REGTYPE
            or member.sparse is not None or not 0 < member.size <= 25_000_000):
        raise ValueError(f'Expected regular file {name} in pack_pairs order')
    raw = archive.extractfile(member).read()
    if sha256(raw).hexdigest() != row[pool + '_sha256']:
        raise ValueError(f'Content digest mismatch in {name}')
    data = json.loads(raw)
    task, = data['tasks']
    source = data['provenance']
    if (data['schema_version'] != 1 or source['kind'] != 'public'
            or source['panel'] != PANELS[pool] or task['domain'] != 'tau'
            or task['title'] != row['task_id'] or task['requirements'] != []
            or task['provenance'] != dict(source, source_id=row['task_id'])):
        raise ValueError(f'Task mismatch in {name}')
    expected = {key for key, j in jobs.items() if key == row['query_job_id'] or
                (j['role'] == 'support' and (j['repeat'] == '1' if pool == 'multi'
                                             else j['alias'] == PANELS[pool]))}
    tracks = {t['id']: t for t in task['trajectories']}
    if len(task['trajectories']) != 6 or len(tracks) != 6 or set(tracks) != expected:
        raise ValueError(f'Unexpected jobs in {name}')
    for key, track in tracks.items():
        j, meta = jobs[key], track['provenance']
        role = 'query' if key == row['query_job_id'] else 'support'
        if (track['role'] != role or j['role'] != role or track['model'] != j['model']
                or meta['study'] != source['study'] or meta['study'] != j['study']
                or meta['alias'] != j['alias'] or meta['repeat'] != int(j['repeat'])
                or meta['seed'] != int(j['seed'])):
            raise ValueError(f'Job metadata mismatch in {name}')
    public = {k: task[k] for k in ('goal', 'policy', 'tools')}
    return public, tracks


def events(track):
    steps = track['steps']
    if (len(steps) < 3 or len(steps) % 2 != 1 or steps[0]['role'] != 'user'
            or any(s['role'] != 'assistant' for s in steps[1::2])
            or any(s['role'] not in ('user', 'tool') for s in steps[2::2])):
        raise ValueError('Invalid trajectory roles')
    result = []
    for step in steps:
        event = {k: step[k] for k in ('role', 'content', 'tool_name', 'arguments') if k in step}
        if step['role'] == 'user':
            event['content'] = step['content'].replace('###STOP###', '').strip()
            if event['content'] in ('', 'Customer:'):
                continue
        result.append(event)
    return result


def token(*keys):
    return sha256('|'.join(keys).encode()).hexdigest()[:20]


def save(path, obj):
    data = (json.dumps(obj, ensure_ascii=False, sort_keys=True) + '\n').encode()
    with path.open('xb') as f:
        f.write(data)
    return sha256(data).hexdigest()


def prepare(archive, row, jobs, choices, stage):
    task, query = row['task_id'], row['query_job_id']
    public, multi = read_panel(archive, row, 'multi', jobs)
    other, repeats = read_panel(archive, row, 'repeats', jobs)
    shared = set(multi) & set(repeats)
    if (public != other or len(shared) != 2 or query not in shared
            or any(multi[k] != repeats[k] for k in shared)
            or len({t['provenance']['prompt_sha256'] for t in (*multi.values(), *repeats.values())}) != 1):
        raise ValueError(f'Inconsistent task, prompt or shared trajectories for {task}')
    topic = token('topic', task)
    qid = token('query', task)
    blinded = {k: events(t) for k, t in (multi | repeats).items()}
    qhash = save(stage / 'queries' / f'{qid}.json', dict(topic=topic, events=blinded.pop(query)))
    groups = {}
    for pool, tracks in [('multi', multi), ('repeats', repeats)]:
        for method in METHODS:
            choice = choices[task, pool, method]
            pair = [choice['job_a'], choice['job_b']]
            if (len(set(pair)) != 2 or not set(pair) <= set(tracks) - {query}
                    or sum(len(tracks[k]['steps']) // 2 for k in pair) != int(choice['total_turns'])):
                raise ValueError(f'Invalid frozen pair for {task} {pool} {method}')
            pair.sort(key=lambda k: token('order', k))
            gid = token('generation', task, pool, method)
            payload = dict(public, topic=topic, examples=[blinded[k] for k in pair])
            digest = save(stage / 'generation' / f'{gid}.json', payload)
            groups[gid] = dict(pool=pool, method=method, jobs=pair, sha256=digest)
    return dict(topic=topic, source=row, query_id=qid, query_sha256=qhash, generation=groups)


def ingest(path, out, rows, jobs, choices):
    """Stage privately and publish only after the last archive member is checked."""
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / 'result'
        stage.mkdir(mode=0o700)
        (stage / 'generation').mkdir()
        (stage / 'queries').mkdir()
        with gzip.open(path, 'rb') as stream, tarfile.open(fileobj=stream, mode='r|', bufsize=512) as archive:
            records = [prepare(archive, r, jobs[r['task_id']], choices, stage) for r in rows]
            if archive.next() is not None or stream.read(10241).strip(b'\0') or stream.read(1):
                raise ValueError('Unexpected trailing archive data')
        save(stage / 'provenance.json', records)
        stage.rename(out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    try:
        ingest(parser.parse_args().archive, OUTPUT, *inputs())
    except (ValueError, OSError, KeyError, EOFError, tarfile.TarError) as exc:
        raise SystemExit(str(exc))
    print(f'Verified 328 panels. Saved 984 support pairs and 164 queries under {OUTPUT}')
