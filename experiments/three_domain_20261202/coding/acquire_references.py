"""Match published SWE-bench verdicts to frozen public patches; never run a downloaded patch."""
import concurrent.futures
import datetime as dt
import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(p):
    return json.loads(p.read_text())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def acquire(row):
    task = row['instance_id']
    name = Path(row['path']).stem
    url = row['native_source'].split('/trajs/')[0] + '/logs/' + task + '/'
    dest = ROOT / 'upstream' / name
    dest.mkdir(exist_ok=True, parents=True)
    evidence = {}
    for filename in ['report.json','patch.diff']:
        path = dest / filename
        if not path.exists():
            try:
                raw = urllib.request.urlopen(url+filename, timeout=40).read()
            except OSError as exc:
                evidence[filename] = {'url':url+filename,'error':str(exc)}
                continue
            path.write_bytes(raw)
        evidence[filename] = {'url':url+filename,'sha256':sha(path.read_bytes())}
    traj = read(ROOT / row['path'])
    patch = traj['submitted_patch'].encode()
    pre = dest/'patch.diff'
    rep = dest/'report.json'
    matched = pre.exists() and pre.read_bytes()==patch
    report = read(rep) if rep.exists() else {}
    published = report.get(task, report).get('resolved')
    return {'query':name,'published_resolved':published,'exact_patch':matched,'state':('satisfied' if published else 'violated') if type(published) is bool and matched else None,'sources':evidence}


if __name__=='__main__':
    frozen = read(ROOT/'freeze.json')
    for name, digest in frozen['sha256'].items():
        assert sha((ROOT/name).read_bytes())==digest
    rows=[r for r in read(ROOT/'sources.json') if r['role']=='query']
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(acquire,rows))
    (ROOT/'function_reference.json').write_text(json.dumps({'recorded_at':dt.datetime.now(dt.timezone.utc).isoformat(),'reference':'Published SWE-bench tests of exact-byte matched submitted patch; no local replay or process evaluation.','rows':records},indent=2)+'\n')
    print([(r['query'],r['exact_patch'],r['state']) for r in records])
