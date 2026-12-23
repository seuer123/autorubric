"""Collect only official policy, troubleshooting docs, and code defining actor/tool surfaces."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import urllib.request
BASE=Path(__file__).resolve().parent
REPO='https://github.com/sierra-research/tau2-bench'
API='https://api.github.com/repos/sierra-research/tau2-bench'
RAW='https://raw.githubusercontent.com/sierra-research/tau2-bench/'
COMMIT='c60471675690a1f26cdb8419dbb7ed2142f149d1'
DOC='data/tau2/domains/telecom/'
CODE='src/tau2/domains/telecom/'
FILES=[DOC+k for k in ('main_policy.md','tech_support_manual.md','tech_support_workflow.md')]+[CODE+k for k in ('environment.py','tools.py','user_tools.py')]
def h(x):return hashlib.sha256(x).hexdigest()
def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'research-telecom-source-verification/1'})
    with urllib.request.urlopen(req,timeout=25)as r:
        b=r.read(2_000_001);assert len(b)<=2_000_000;return b
def save(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
def j(p,v):save(p,(json.dumps(v,indent=2,ensure_ascii=False)+'\n').encode())
def main():
    a=API+'/git/ref/tags/v1.0.1';tag=get(a);meta=json.loads(tag)['object'];b=meta['url'];obj=get(b);actual=json.loads(obj)['object']['sha']
    assert actual=='fc0055dc4e0a316c3f83133267fbd6faaa770992'
    tagrows=[{'url':url,'sha256':h(v),'bytes':len(v)} for url,v in ((a,tag),(b,obj))]
    def fetch(job):
        rev,path=job;url=RAW+rev+'/'+path;folder=BASE/'upstream'/rev;dest=folder/path
        if dest.exists():raw=dest.read_bytes()
        else:raw=get(url);save(dest,raw)
        return {'commit':rev,'path':path,'sha256':h(raw),'bytes':len(raw),'link':REPO+'/blob/'+rev+'/'+path}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5)as ex:rows=list(ex.map(fetch,((rev,f)for rev in (COMMIT,actual)for f in FILES)))
    earlier={r['path']:r['sha256']for r in rows if r['commit']==actual}
    j(BASE/'policy_sources.json',{'submission_commit':COMMIT,'version_tag':'v1.0.1','annotated_tag_object':meta['sha'],'tag_commit':actual,
          'tag_api_receipts':tagrows,'sources':rows,'equal_to_release_by_path':{r['path']:earlier[r['path']]==r['sha256']for r in rows if r['commit']==COMMIT}})
    print('Verified public policy/tool sources',len(rows),'files across two revisions.')
if __name__=='__main__':main()
