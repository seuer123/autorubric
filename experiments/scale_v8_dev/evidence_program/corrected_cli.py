"""Replay the exact same frozen rule and Query bytes with the independently testable parser fix."""
import sys
from pathlib import Path
import cli
from cli import D,E,L,save,sha,h,verify_lock,queries,cohorts,ARMS
from corrected import run
V=D/'corrected'
def freeze():
 save(V/'plan.json',{'reason':'Post-unblinding parser defect: English typography puts sentence periods/commas inside a closing quotation mark. A literal field comparison counted otherwise equal values as status contradictions. Remove only edge sentence punctuation, no token synonyms, no IDs, no state rewrites. Retain initial sealed outputs and re-execute all 520 packets from identical programs. Changes are an engineering correction on seen data, not new experiment.','code_sha256':sha(D/'corrected.py'),'entrypoint_sha256':sha(D/'corrected_cli.py'),'old_witness_lock':sha(D/'witnesses.lock.json'),'old_result_lock':sha(D/'results.lock.json'),'common_program_lock':sha(D/'compiled.lock.json')})
def replay():
 verify_lock(D/'compiled.lock.json');plan=L(V/'plan.json');assert sha(D/'corrected.py')==plan['code_sha256'] and sha(D/'corrected_cli.py')==plan['entrypoint_sha256']
 frozen=L(D/'replays.json');rules={(s['task'],s['arm']):s for s in L(D/'compiled.json')};bases={tag:b for tag,b,_ in cohorts()};out=[];diff=[]
 for before in frozen:
  c=rules[before['task'],before['arm']];code=L(D/c['file']);assert sha(D/c['file'])==before['rules_hash']
  q,ev,path=next(x for x in queries(c['cohort'],bases[c['cohort']],c['task']) if x[0]==before['query']);assert h(ev)==before['same_query_events_hash']
  after={**before,**run(code,ev)};out.append(after)
  old=before['local_relations'];new=after['local_relations'];assert len(old)==len(new)
  for x,y in zip(old,new):
   if x==y:continue
   assert x['rule']=='reported_field' and x['state']=='contradiction' and y['state']=='compatible' and {**x,'state':y['state']}==y
   diff.append({'cohort':c['cohort'],'task':c['task'],'arm':c['arm'],'query':q,'event':y['event'],'quoted_text':y['quote'],'receipt':y['evidence'][-1]})
 save(V/'replays.json',out);save(V/'changed_local_facts.json',diff)
 save(V/'witnesses.lock.json',{'files':{'replays.json':sha(V/'replays.json'),'changed_local_facts.json':sha(V/'changed_local_facts.json'),'plan.json':sha(V/'plan.json')}})
def compare():
 # Same comparator code and sources; only the sealed replay file is redirected.
 original=cli.L;vpath=cli.D
 def redirect(path):
  if path in (D/'replays.json',D/'witnesses.lock.json'):return original(V/path.name)
  return original(path)
 def check(path):
  if path==D/'witnesses.lock.json':
   for k,x in original(V/path.name)['files'].items():assert sha(V/k)==x
  else:verify_lock(path)
 original_save=cli.save
 def output(path,x):return original_save(V/path.name,x)
 old_seal=cli.seal
 def seal(name,paths):return original_save(V/(name+'.lock.json'),{'files':{p.name:sha(V/p.name) for p in paths}})
 try:
  cli.L=redirect;cli.verify_lock=check;cli.save=output;cli.seal=seal;cli.compare()
 finally:cli.L=original;cli.verify_lock=verify_lock;cli.save=original_save;cli.seal=old_seal
if __name__=='__main__':
 if len(sys.argv)>1 and sys.argv[1]=='run-one':
  import json
  code=L(Path(sys.argv[2]));src=L(Path(sys.argv[3]));print(json.dumps(run(code,src.get('query',src)['events']),ensure_ascii=False,indent=2))
 else:
  {'freeze':freeze,'replay':replay,'compare':compare}[sys.argv[1]]()
