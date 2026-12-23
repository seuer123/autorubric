"""Fallback issuer for official coding references, strictly gated behind frozen forecasts."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path
import time
from urllib.parse import urlparse
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from execute import RUN,load,save,sha,req,shared
from hashlib import sha256

def offline_gate(expected):
    for stage in ('design','generation','evaluation_inputs','predictions'):
        path=RUN/(stage+'.lock.json')
        req(path.is_file(),'Forecast stage still open')
        shared.verify(path)
    req(sha(RUN/'predictions.lock.json')==expected,'Forecast digest')
    scores=load(RUN/'predictions.json')['rows']
    req(len(scores)==len({(r['task'],r['query'],r['arm'])for r in scores})==208,'Planned forecasts')

def acquire(path,url):
    if path.exists():return path.read_bytes(),0
    for attempt in range(1,4):
        try:
            with urlopen(Request(url,headers={'User-Agent':'SWEbench-coding-research-archive/1'}),timeout=25) as response:
                req(response.geturl()==url,'Unexpected archive redirect')
                data=response.read(5_000_001)
            req(len(data)<=5_000_000,'Oversize official reference')
            path.parent.mkdir(parents=True,exist_ok=True)
            temp=path.with_suffix(path.suffix+'.tmp')
            temp.write_bytes(data);temp.replace(path);return data,attempt
        except HTTPError as exc:
            if exc.code in (401,403,404) or attempt==3:raise
        except OSError:
            if attempt==3:raise
        time.sleep(attempt)

def bind(task,query,role,root):
    target=root/task/query
    source=role['source_url'];u=urlparse(source);tail='/trajs/'+task+'/'+task+'.traj.json'
    req(u.scheme=='https' and u.hostname=='swe-bench-submissions.s3.amazonaws.com' and u.path.startswith('/bash-only/') and
        u.path.endswith(tail) and not u.query and source.split('/bash-only/',1)[1].split('/')[0]==role['source_run'],'Unexpected source locator')
    base=source[:-len(tail)]+'/logs/'+task+'/'
    row=dict(task=task,query=query,frozen_patch_sha256=role['patch_sha256'],state=None,missing_reason=None,
             patch_url=base+'patch.diff',report_url=base+'report.json',source_trace_url=source)
    try:
        for f,name in [('patch.diff','patch'),('report.json','report')]:
            file=target/f;data,calls=acquire(file,base+f);h=sha256(data).hexdigest()
            row['official_'+name+'_sha256']=h;row['official_'+name+'_path']=str(file);row[name+'_requests_this_pass']=calls
            if name=='patch':req(h==role['patch_sha256'],'official patch mismatch')
        d=json.loads(data);resolved=d.get(task,d).get('resolved');req(type(resolved)is bool,'missing official Boolean')
        row['state']='satisfied' if resolved else 'violated'
    except (OSError,ValueError,KeyError,TypeError) as exc:
        row['missing_reason']=('HTTP '+str(exc.code) if isinstance(exc,HTTPError) else
                              type(exc).__name__+(': '+str(exc)[:100] if isinstance(exc,ValueError) else ''))
    return row

def main(expected):
    offline_gate(expected)
    dest=RUN/'official_reference.json'
    if dest.exists():
        req(load(dest)['coding_prediction_lock_sha256']==expected,'Existing publication belongs to another run')
        return
    root=RUN/'official_source'/expected
    slots=[(t['task'],q,t['roles'][q],root) for t in load(RUN/'materials.json')['tasks']for q in ('Q1','Q2')]
    with ThreadPoolExecutor(max_workers=4) as ex:
        rows=list(ex.map(lambda args:bind(*args),slots))
    save(dest,dict(coding_prediction_lock_sha256=expected,rows=rows,issuer='Post-freeze pinned public SWE-bench submission archive (no local evaluation).',issuer_sha256=sha(Path(__file__))))
    print('Issued official coding references',sum(r['state'] is not None for r in rows),'of',len(slots))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--expected-prediction-lock',required=True);a=p.parse_args();main(a.expected_prediction_lock)
