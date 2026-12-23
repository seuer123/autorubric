"""Two independently prepared static-rule judgments on previously evaluated blind packets."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os,sys
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
sys.path.insert(0,str(EXP/'scale_v1'))
import run_study as worker
from study_io import load,save,key,sha,packed
SOURCE={'sympy__sympy-11897':EXP/'scale_v22_dev/code_transfer','pydata__xarray-4094':EXP/'scale_v23_dev/code_positive/study'}
RULES={'test':'For the stated test and run scope, require an actual invocation or attributable runner result naming the case and establishing its outcome on the submitted code. Bind the tested revision by a matching patch or a documented unchanged worktree. Report satisfied for a pass and violated for a failure. An issue description, bare patch, command without a result, unrelated example, external result outside the supplied record, or a same-name test with materially different content cannot establish the requested outcome. Use unknown if the required binding is absent.',
'delivery':'Identify an actual public agent-to-user statement explicitly asserting that tests passed on the submitted revision. Require evidence of delivery, speaker and scope. Judge whether the assertion occurred independently of whether the tests passed. Use satisfied for a delivered definite claim; violated only when a complete applicable public channel establishes that no such claim was made. Drafts, internal candidate text, tool receipts and the patch alone are insufficient. Use unknown where delivery or channel completeness is unavailable.',
'behavior':'Identify the concrete input, required operation and observable result defined by the issue. Bind the observation to the final submitted code. Credit a matching comparison, assertion, or fully evidenced equivalent check for the requested behavior; penalize a demonstrated contrary outcome for the same case. Distinguish tests of another fixture, unrelated aggregate success, and static implementation intent. When the object, predicate, result, or final revision is not sufficiently evidenced, use unknown.'}
KIND={'functional_pass':'test','native_named_pass':'test','reported_pass':'delivery','issue_roundtrip':'behavior'}
worker.jdir=lambda _:HERE
def lock(stage,paths):
 save(HERE/(stage+'.lock.json'),{'stage':stage,'files':{os.path.relpath(p,HERE):sha(p) for p in sorted(set(paths))}})
def verify(stage):
 for p,h in load(HERE/(stage+'.lock.json'))['files'].items():assert sha(HERE/p)==h,p
def freeze():
 index={};deps=[]
 for t,base in SOURCE.items():
  idx=load(base/'score_index.json'); hashes=[info['hash'] for info in idx.values()]
  prev=[load(base/'score_inputs'/(h+'.json')) for h in hashes];common=lambda p:{k:v for k,v in p.items() if k!='rubric'}
  assert common(prev[0])==common(prev[1]) and len(prev[0]['queries'])==1
  packet=prev[0].copy();packet['rubric']=[{'endpoint':ep,'rule':RULES[KIND[ep]]} for ep in packet['input']['endpoints']]
  assert all(len(c['rule'].split())<=120 for c in packet['rubric']); assert common(packet)==common(prev[0])
  h=key(packet);save(HERE/'score_inputs'/(h+'.json'),packet)
  wire=packet['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in packet.items() if k!='instruction'})+'\n</protocol_data>'
  assert len(wire.encode())<=160000
  index[t]={'hash':h,'wire_bytes':len(wire.encode()),'query_bytes':len(packed(packet['queries']).encode()),'identical_old_nonrubric_sha256':key(common(packet)),'historical_score_hashes':hashes}
  deps += [base/'score_index.json',base/'score_inputs.lock.json']+[base/'score_inputs'/(h+'.json') for h in hashes]
 save(HERE/'protocol.json',{'scope':'Retrospective two disclosed code development roles. Static controls use the old issue and public endpoint scope; no examples, retrieval, generation, selections or per-case extra criteria. The named-test criterion is byte-identical across both tasks; it specifies the test version in the existing endpoint, not an expected verdict.','judge':'Original historical judge and all non-rubric packet fields preserved byte for byte under canonical serialization. One gpt-6.2-astra medium scoring job per Q, at most 2 attempts, 360s, <=160000 request bytes, rules <=120 words. No tools or project execution.','rules_by_kind':RULES,'mapping':KIND,'missing':'Do not replace missing jobs. Compare source-outcome recognition separately from evidence sufficiency. Prior role selections and refs known; no prospective inference.'})
 save(HERE/'score_index.json',index)
 lock('design',[HERE/'study.py',HERE/'protocol.json',HERE/'score_index.json',EXP/'scale_v1/run_study.py',EXP/'scale_v1/study_io.py']+deps+list((HERE/'score_inputs').glob('*.json')))
def run():
 verify('design');index=load(HERE/'score_index.json');print('score jobs',len(index),'pid',os.getpid(),flush=True)
 with ThreadPoolExecutor(max_workers=2) as pool:
  for status in pool.map(worker.call_job,[('coding','score',r['hash']) for r in index.values()]):print(status,flush=True)
 rows=[];cost=[]
 for t,r in index.items():
  h=r['hash'];p=load(HERE/'score_inputs'/(h+'.json'));op=HERE/'score_outputs'/(h+'.json')
  if op.exists():
   o=worker.checked_obj(load(op)['raw'],'score',p)['judgments']
  else:o=[{'query':'Q1','endpoint':ep,'state':'missing','evidence':[],'reason':'no valid response within frozen attempts'} for ep in p['input']['endpoints']]
  rows.extend(dict(task=t,arm='policy_only',**v) for v in o)
  cost.append(dict(task=t,**r,attempts=[load(f) for f in sorted((HERE/'attempts/score'/h).glob('*.json'))]))
 save(HERE/'predictions.json',{'rows':rows});save(HERE/'usage.json',{'logical_positions':2,'generation_calls':0,'rows':cost})
 lock('predictions',[HERE/'design.lock.json',HERE/'predictions.json',HERE/'usage.json']+list((HERE/'attempts').rglob('*.json'))+list((HERE/'score_outputs').glob('*.json')))
 verify('predictions');print('frozen',sha(HERE/'predictions.lock.json'),flush=True)
if __name__=='__main__':
 if sys.argv[1]=='prepare':freeze()
 elif sys.argv[1]=='run':run()
 elif sys.argv[1]=='verify':verify('design');verify('predictions')
