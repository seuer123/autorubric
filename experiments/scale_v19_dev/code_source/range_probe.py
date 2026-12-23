"""Download fixed slices of official archival objects; never execute trajectory contents."""
from pathlib import Path
import json,os,urllib.request,urllib.parse,xml.etree.ElementTree as ET,re,hashlib
from concurrent.futures import ThreadPoolExecutor
H=Path(__file__).resolve().parent;C=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v18-code-source');NS='{http://s3.amazonaws.com/doc/2006-03-01/}';ROOT='https://swe-bench-submissions.s3.amazonaws.com/'
RUNS=['20250226_sweagent_claude-3-7-sonnet-20250219','20250526_sweagent_claude-4-sonnet-20250514']
OLD=H.parents[1]/'scale_v18_dev/code_source'
def sha(b):return hashlib.sha256(b).hexdigest()
def binding(t,r):
    p=C/r/t/'trajs/listing.xml';s=json.loads((OLD/'sources.json').read_bytes());w=next(v for v in s['rows'] if v['task']==t and v['run']==r and v['role']=='trajs');assert sha(p.read_bytes())==w['index_sha256']
    m,=[m for m in ET.fromstring(p.read_bytes()).findall(NS+'Contents') if m.findtext(NS+'Key').endswith('.traj')]
    return m.findtext(NS+'Key'),int(m.findtext(NS+'Size')),m.findtext(NS+'ETag')
def get(t,r,start,stop):
    k,n,tag=binding(t,r);assert 0<=start<=stop<n
    url=ROOT+urllib.parse.quote(k,safe='/')+'?audit_range='+str(start)+'-'+str(stop)
    req=urllib.request.Request(url,headers={'Range':f'bytes={start}-{stop}','If-Match':tag,'Accept-Encoding':'identity'})
    with urllib.request.urlopen(req,timeout=15) as resp:
        actual=resp.headers.get('Content-Range');assert resp.status==206 and actual==f'bytes {start}-{stop}/{n}' and resp.headers['ETag']==tag,(resp.status,actual)
        b=resp.read(stop-start+2);assert len(b)==stop-start+1
    return b,{'start':start,'stop':stop,'object_bytes':n,'etag':tag,'sha256':sha(b),'bytes':len(b),'object_url':ROOT+urllib.parse.quote(k,safe='/')}
def go(x):
    t,r=x;k,n,tag=binding(t,r)
    try:
        b,rec=get(t,r,n-131072,n-1)
        # Only source JSON key markers; no reasoning or command text is returned.
        print(t,r[:8],{k:[m.start() for m in re.finditer(bb,b)][-2:] for k,bb in [('info',rb'(?m)^  "info":'),('submission',rb'(?m)^    "submission":'),('replay',rb'(?m)^  "replay_config":')]},rec['sha256'][:8],flush=True)
    except Exception as e:print(t,r[:8],type(e).__name__,str(e)[:110])
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(go,[(t,r) for t in ['sympy__sympy-11897','sympy__sympy-11870'] for r in RUNS]))
