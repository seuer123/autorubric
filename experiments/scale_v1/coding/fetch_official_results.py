"""Open official functional references only after both research locks verify."""
import argparse
import collections
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

ARMS=('random','coverage','contrast_direct','contrast_scoped')
STATES={'satisfied','violated','unknown','not_applicable'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(p):
    return json.loads(p.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def safe_path(base, name):
    p=(base/name).resolve()
    require(p.is_relative_to(base.resolve()),'Path escapes experiment root')
    return p


def verify_lock(scale, path):
    lock=read(path)
    require(isinstance(lock.get('stage'),str) and lock['stage'] and lock.get('files'),'Empty stage or checksum map')
    for name,expected in lock['files'].items():
        require(isinstance(expected,str) and len(expected)==64,'Invalid checksum')
        require(sha(safe_path(scale,name).read_bytes())==expected,'Frozen file differs: '+name)
    return lock


def load_plan(scale, expected_prediction_lock):
    run=scale/'runs/coding'
    pn='runs/coding/predictions.json';gn='runs/coding/generation.lock.json'
    gp=scale/gn;pp=run/'predictions.lock.json'
    require(sha(pp.read_bytes())==expected_prediction_lock,'Predictions lock differs from expected digest')
    glock=verify_lock(scale,gp)
    plock=verify_lock(scale,pp)
    require(gn in plock['files'] and pn in plock['files'],'Predictions lock lacks generation lock or predictions')
    require(glock['stage']=='generation' and plock['stage']=='predictions', 'Unexpected lock stages')
    require(any(n.startswith('runs/coding/gen_outputs/') for n in glock['files']), 'Generation lock lacks generated rubric outputs')
    corpus=scale/'coding'; idx=read(corpus/'validation.json')
    for name in ['development.json','protocol.json','slate_freeze.json']:
        require(sha((corpus/name).read_bytes())==idx['index_sha256'][name],'Corpus index differs: '+name)
    slots={}
    for task in read(corpus/'development.json')['tasks']:
        mani=task['query_manifest_path']
        require(sha(safe_path(corpus,mani).read_bytes())==idx['files_sha256'][mani],'Query manifest differs')
        for q in read(corpus/mani)['queries']:
            key=(task['task_id'],q['id'])
            require(key not in slots,'Duplicate planned Query')
            slots[key]=q
    rows=[r for r in read(scale/pn)['rows'] if r['endpoint']=='function']
    expected={(task,q,arm) for task,q in slots for arm in ARMS}
    keys={(r['task'],r['query'],r['arm']) for r in rows}
    require(keys==expected and len(rows)==len(expected),'Incomplete, extra or repeated planned functional predictions')
    require(all(r['state'] in STATES and r.get('reason') and isinstance(r.get('evidence'),list) for r in rows),'Invalid state or missing reason/evidence')
    return slots,rows


def upstream_urls(task, query):
    url=query['native_source_url']; u=urlparse(url)
    require(u.scheme=='https' and u.netloc=='swe-bench-submissions.s3.amazonaws.com' and '/trajs/' in u.path and not u.query,'Unexpected trajectory origin')
    require(task in u.path.split('/') and query['upstream']['official_labels_read'] is False,'Mismatched task or boundary')
    prefix=url.split('/trajs/',1)[0]+'/logs/'+task+'/'
    refs=query['upstream']['artifacts']
    require(all(refs[n]['url']==prefix+n for n in ['patch.diff','report.json']),'Reference locators inconsistent')
    return prefix


def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url),timeout=30) as response:
                data=response.read(5_000_001)
                require(len(data)<=5_000_000,'Reference exceeds byte budget')
                return data
        except OSError:
            if attempt==2:
                raise
            time.sleep(attempt+1)


def atomic_create(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(data)
    try:
        try:
            os.link(tmp,path)
        except FileExistsError:
            require(path.read_bytes()==data, 'Concurrent or historical archive has different content')
    finally:
        tmp.unlink()


def reference(task, query, destination, read_url):
    prefix=upstream_urls(task,query)
    result={'task':task,'query':query['id'],'endpoint':'function','state':None,'resolved':None}
    def get(name):
        p=destination/name
        data=p.read_bytes() if p.exists() else read_url(prefix+name)
        atomic_create(p,data)
        result[name]={'url':prefix+name,'sha256':sha(data),'bytes':len(data)}
        return data
    try:
        patch=get('patch.diff')
        require(sha(patch)==query['patch_sha256'],'Published patch differs from frozen Query')
        result['exact_patch']=True
        report=json.loads(get('report.json'))
        value=report.get(task,report).get('resolved')
        require(isinstance(value,bool),'Absent or nonboolean resolved flag')
        result.update(resolved=value,state='satisfied' if value else 'violated',status='available')
    except (OSError,ValueError,AttributeError,TypeError) as e:
        result.update(status='unavailable',reason=str(e))
    return result


def run(scale, lock_sha):
    slots,rows=load_plan(scale,lock_sha)
    target=scale/'coding'/'unsealed'/lock_sha
    def one(item):
        (task,q),source=item
        return reference(task,source,target/task/q,fetch)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        refs=list(pool.map(one,slots.items()))
    by={(r['task'],r['query']):r for r in refs}
    stats={}
    for arm in ARMS:
        cells=[(r['state'],by[r['task'],r['query']]['state']) for r in rows if r['arm']==arm]
        stats[arm]={'planned':len(cells),'reference_available':sum(b is not None for _,b in cells),
                    'matched':sum(a==b for a,b in cells),'official_failures':sum(b=='violated' for _,b in cells),
                    'missed_failures':sum(b=='violated' and a!='violated' for a,b in cells),
                    'official_successes':sum(b=='satisfied' for _,b in cells),'false_violations':sum(b=='satisfied' and a=='violated' for a,b in cells),
                    'abstentions':sum(a=='unknown' for a,_ in cells)}
    result={'prediction_lock_sha256':lock_sha,'records':refs,'arms':stats,'examined':'Published exact-patch functional test verdicts only; no local run.'}
    payload=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
    p=target/'results.json'
    if all(r['status']=='available' for r in refs):
        atomic_create(p,payload)
    else:
        stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        atomic_create(target/('incomplete_'+stamp+'.json'),payload)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--expected-predictions-lock-sha256',required=True)
    a=p.parse_args()
    result=run(Path(__file__).resolve().parent.parent,a.expected_predictions_lock_sha256)
    print(json.dumps(result['arms'],indent=2))
