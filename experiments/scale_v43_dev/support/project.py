"""Acquire exactly S1/S2/S3 and public task.md in a separately locked TAC roster."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip,hashlib,io,json,re,sys,time
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.parse import quote
from urllib.request import Request,urlopen
from projection import sha,fmt,run_projection,compare

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
EXP='TheAgentCompany/experiments';BEN='TheAgentCompany/TheAgentCompany'
EXPREV='f9b1e9411fcb554e76509a0e1bc8fe7f8b0e69d6';BENREV='de36f6e74da992b18b877c437d936b7cb64a8105'
ROLES=('S1','S2','S3')

def immutable(p,data):
    if p.exists():assert p.read_bytes()==data,p.name
    else:p.write_bytes(data)

def binding(tid,role,obj):
    assert role in ('prompt',*ROLES) and re.fullmatch(r'[a-z0-9-]+',tid)
    repo,rev,path=obj['repository'],obj['revision'],obj['path'];blob=obj['blob'];size=obj['size']
    assert re.fullmatch('[0-9a-f]{40}',blob) and isinstance(size,int) and 0<size<=4_000_000
    if role=='prompt':assert(repo,rev,path)==(BEN,BENREV,f'workspaces/tasks/{tid}/task.md')
    else:
        assert (repo,rev)==(EXP,EXPREV) and re.fullmatch(r'evaluation/1\.0\.0/20241217_OpenHands-0\.14\.2-[a-zA-Z0-9.\-]+/trajectories/traj_'+re.escape(tid)+r'-image\.json\.gz',path)
    return {'repository':repo,'revision':rev,'path':path,'blob':blob,'size':size}

def fetch(obj):
    url='https://raw.githubusercontent.com/'+obj['repository']+'/'+obj['revision']+'/'+quote(obj['path'])
    for n in range(3):
        try:
            with urlopen(Request(url,headers={'User-Agent':'fixed-simulated-office-source-check'}),timeout=18) as r:b=r.read(obj['size']+1)
            break
        except (HTTPError,URLError,TimeoutError) as ex:
            if n==2 or isinstance(ex,HTTPError) and ex.code not in (408,429,500,502,503,504):raise
            time.sleep(1+n)
    assert len(b)==obj['size'] and hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==obj['blob'],'byte_binding_failed'
    return b

def support(task,role,obj,prompt):
    b=fetch(obj)
    with gzip.GzipFile(fileobj=io.BytesIO(b)) as g:raw=g.read(64_000_001)
    if len(raw)>64_000_000:raise ValueError('decompressed_size_cap')
    body=json.loads(raw);receipt={**obj,'compressed_sha256':sha(b),'decompressed_bytes':len(raw),'decompressed_sha256':sha(raw)}
    return run_projection(role,body,prompt,receipt)

def collect(task,prompt_obj,role_obj):
    p=binding(task,'prompt',prompt_obj);binds={s:binding(task,s,role_obj[s]) for s in ROLES}
    assert len({b['blob'] for b in binds.values()})==len(ROLES)
    base={'task':task,'prompt_source':p,'roles':[],'failures':[]}
    try:
        pb=fetch(p);prompt=pb.decode();base['prompt_sha256']=sha(pb);base['nonempty_public_line_sha256']=[sha(s.strip().encode()) for s in prompt.splitlines() if s.strip()]
    except Exception as err:
        base['failures'].append({'role':'prompt','type':type(err).__name__});return base
    sigs={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={s:pool.submit(support,task,s,binds[s],prompt) for s in ROLES}
        for s,job in futures.items():
            try:row,sig=job.result();base['roles'].append(row);sigs[s]=sig
            except Exception as err:base['failures'].append({'role':s,'type':type(err).__name__,'safe_reason':str(err) if isinstance(err,ValueError) and str(err) in {'empty_or_unrecognized_native_array','unknown_native_record','non_schema_event_kind','nonobject_event','decompressed_size_cap'} else None})
    roles=base['roles'];base['duplicate_comparisons']=compare(roles,sigs)
    base['first_user_message_byte_identical_all_roles']=len(roles)==3 and all(v['root_user_content_hashes'] for v in roles) and len({v['root_user_content_hashes'][0] for v in roles})==1
    first_receipts=[]
    for v in roles:
        if v['public_prompt_anchors']:
            eid=v['public_prompt_anchors'][0]['id'];first_receipts.extend(e['content_sha256'] for e in v['events'] if e['id']==eid)
    base['full_readback_receipts_byte_identical_across_all_roles']=len(first_receipts)==3 and len(set(first_receipts))==1
    return base

def registered(digest):
    lock=(BASE/'registration.lock.json').read_bytes();assert re.fullmatch('[0-9a-f]{64}',digest) and sha(lock)==digest
    m=(BASE/'manifest.json').read_bytes();assert sha(m)==json.loads(lock)['files']['manifest.json']
    manifest=json.loads(m);tasks=manifest['tasks'];assert len(tasks)==len({t['task'] for t in tasks})==12
    for t in tasks:
        assert set(t['roles'])=={'Q1',*ROLES} and len({a['provider'] for a in t['roles'].values()})==4
    return tasks,sha(m)

def generate(digest):
    tasks,manifest_hash=registered(digest);(HERE/'cases').mkdir(exist_ok=True)
    for t in tasks:
        task=t['task'];case=collect(task,t['prompt'],{s:t['roles'][s] for s in ROLES});case.update(registration_sha256=digest,manifest_sha256=manifest_hash,group=t['family']);immutable(HERE/'cases'/(task+'.json'),fmt(case));print(task,len(case['roles']),len(case['failures']),flush=True)

if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('--registration-sha',required=True);args=cli.parse_args();generate(args.registration_sha)
