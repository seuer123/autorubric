"""Bounded projection of the four development issue histories. Only model-visible input and final submission."""
from pathlib import Path
import hashlib,json,sys
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen
from time import sleep
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1];OLD=EXP/'scale_v13_dev/code_admission'
sys.path[:0]=[str(EXP/'scale_v1/coding'),str(EXP/'scale_v2_dev/source_expansion'),str(EXP/'scale_v1')]
from acquire import public_event
from acquire_native import events
from project_json import Document
from study_io import load,save,projection,sha
TASKS=('sympy__sympy-13974','sympy__sympy-20428','matplotlib__matplotlib-24627','scikit-learn__scikit-learn-12682')
hashb=lambda b:hashlib.sha256(b).hexdigest()
def prepare(which):
 if which=='query': assert (HERE/'generation.lock.json').exists()
 import pyarrow.parquet as pq
 cache=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/coding-scale-blind-source.parquet')
 evidence=load(OLD/'evidence.json');q=load(OLD/'queue.lock.json')
 assert sha(cache)==q['original_fixed_dataset']['source_sha256']
 rows=pq.read_table(cache,columns=['instance_id','problem_statement'],filters=[('instance_id','in',list(TASKS))]).to_pylist()
 spec={r['instance_id']:r['problem_statement'] for r in rows}
 selected=[t for t in evidence['results'] if all(not s['same_submitted_patch_as_support'] for s in t['records'] if s['role']=='query')]
 assert [r['id'] for r in selected]==list(TASKS)
 def job(t,s):
  tid=t['id'];dest=HERE/'materials'/tid/(s['record']+'.json')
  if dest.is_file():
   d=load(dest);assert d['source_sha256']==s['native_sha256'];return
  u=s['source'];assert u==f"https://swe-bench-submissions.s3.amazonaws.com/bash-only/{s['source_run']}/trajs/{tid}/{tid}.traj.json"
  for i in range(3):
   try:
    with urlopen(Request(u,headers={'User-Agent':'Fixed visible maintenance archive'}),timeout=40) as res:
     assert res.geturl()==u;raw=res.read(s['indexed_native_bytes']+1)
    break
   except OSError:
    if i==2:raise
    sleep(1+i)
  assert hashb(raw)==s['native_sha256']; doc=Document(raw);f=doc.fields();m,n=f['messages']; es,om,unknown=events(json.loads(raw[m:n]));assert not unknown
  vis=[public_event(e,i) for i,e in enumerate(es)]; di=doc.fields(f['info'][0]);patch=doc.scalar(di['submission']) or ''
  body={'events':vis,'submitted_patch':patch}
  assert hashb((json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(',',':'))+'\n').encode())==s['visible_sha256']
  save(dest,{'source_sha256':s['native_sha256'],'visible_sha256':s['visible_sha256'],'trace':{'trajectory_id':s['record'],**body}})
 for t in selected:
  assert hashb(spec[t['id']].encode())==t['source_issue_sha256']
  save(HERE/'materials'/t['id']/'issue.json',{'objective':spec[t['id']]})
 jobs=[(t,s) for t in selected for s in t['records'] if s['role']==which]
 with ThreadPoolExecutor(max_workers=6) as ex:list(ex.map(lambda z:job(*z),jobs))
if __name__=='__main__':prepare(sys.argv[1])
