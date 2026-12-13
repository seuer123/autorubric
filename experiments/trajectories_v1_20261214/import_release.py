"""Verify and import the pinned masked release. Never execute anything from the archive."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
BANK = ROOT.parent/'local_14770_20261213'
PRIVATE = ROOT/'private'
RUNS = PRIVATE/'runs'
NAME = 'autorubric-local-14770-public'
ARCHIVE = PRIVATE/(NAME+'.tar.gz')
HASH = 'e038769c1f74c5ceb5f3fd3188e1133c0088e567652e2714ef7d00f554664c5a'
URL = 'https://github.com/adamscare/autorubric-local-experiments/releases/download/trajectories-v1/'+ARCHIVE.name
SIZES = {'tau':1650, 'coding':5000,'web':8120}


def check(ok, label):
    if not ok:
        raise ValueError(label)


def csvrows(path):
    with path.open(newline='',encoding='utf8') as f:
        return list(csv.DictReader(f))


def checksum(v):
    return sha256(json.dumps(v, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(',',':')).encode()).hexdigest()


def ledger():
    name = 'results/detail/local_jobs.csv'
    source = BANK/'source'/name
    check(sha256(source.read_bytes()).hexdigest()==json.loads((BANK/'origin.json').read_bytes())['files_sha256'][name],name)
    jobs = {}
    for r in csvrows(source):
        for k in ('seed','repeat'):
            r[k]=int(r[k])
        jobs[r['id']]=r
    check(len(jobs)==14770, 'job count')
    return jobs


def unpack(jobs):
    check(sha256(ARCHIVE.read_bytes()).hexdigest()==HASH, 'archive digest')
    if RUNS.exists():
        return
    paths={f"{NAME}/records/{key.split('-')[0]}/{key}.json":key+'.json' for key in jobs}
    paths.update({NAME+'/'+name:name for name in ['index.csv','summary.json']})
    with TemporaryDirectory(dir=PRIVATE) as tmp:
        out=Path(tmp)/'data'
        out.mkdir(mode=0o700)
        with tarfile.open(ARCHIVE, 'r|gz') as tf:
            for m in tf:
                check(m.name in paths and m.isreg() and not m.sparse and 0<m.size<=25_000_000, m.name)
                dest=out/paths.pop(m.name)
                with dest.open('xb') as f:
                    f.write(tf.extractfile(m).read())
        check(not paths, 'missing members')
        out.rename(RUNS)


def validate(jobs):
    records=csvrows(RUNS/'index.csv')
    check(len(records)==len(jobs) and {r['id'] for r in records}==set(jobs), 'index')
    stats=defaultdict(Counter)
    status=defaultdict(Counter)
    task_counts=defaultdict(Counter)
    for r in records:
        key,d=r['id'],r['domain']
        v=json.loads((RUNS/(key+'.json')).read_bytes())
        digest=v.pop('sha256')
        check(checksum(v)==digest==r['sha256'] and int(r['masked'])==int(r['source_sha256']!=digest), key)
        j=v['job']
        check(j==jobs[key] and key.startswith(d+'-') and all(str(j[k])==r[k] for k in
              ('id','task_id','alias','repeat','role')), key)
        n=len(v['calls'])
        steps=v['steps']
        check(n and len(steps)==2*n+1 and len(v['dropped_pairs'])==n and steps[0]['role']=='user',key)
        check(all(s['id']==f's{i}' for i,s in enumerate(steps)),key)
        tools=0
        for a,b in zip(steps[1::2],steps[2::2]):
            check(a['role']=='assistant' and b['role'] in ('tool','user'),key)
            check(bool(a.get('tool_name'))==(b['role']=='tool'),key)
            if b['role']=='tool':
                tools+=1
                check(a['tool_name']==b['tool_name'] and isinstance(a['arguments'],dict),key)
        check(r['status']==v['status'] and [int(r[k]) for k in ('turns','steps','tool_pairs','invalid_actions')]
              ==[n, len(steps),tools,v['invalid_actions']],key)
        status[d][v['status']]+=1
        task_counts[(d,j['task_id'])][j['role']]+=1
        stats[d].update(episodes=1, turns=n, steps=len(steps), tools=tools, invalid=v['invalid_actions'], masked=int(r['masked']))
        check(int(r['line'])==stats[d]['episodes'],key)
    check(len(task_counts)==1477 and all(c=={'support':9,'query':1} for c in task_counts.values()), 'panel roles')
    check({d:c['episodes'] for d,c in stats.items()}==SIZES,'size')
    counts=json.loads((RUNS/'summary.json').read_bytes())
    check(counts['domains']==stats,'summary')
    origin=json.loads((BANK/'source/results/comparison/source.json').read_bytes())
    check(origin['sha256']==counts['source_archive_sha256'],'source archive fingerprint')
    summary=dict(url=URL, sha256=HASH, release_commit='31c0ca7d28b4236135cab5da5e09c31d5b416815',
                 source_archive_sha256=origin['sha256'], archive_bytes=ARCHIVE.stat().st_size,
                 tasks=len(task_counts), domains=stats,status=status,
                 total=sum(stats.values(),Counter()))
    (ROOT/'verified.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(summary['total'])


if __name__=='__main__':
    jobs=ledger()
    unpack(jobs)
    validate(jobs)
