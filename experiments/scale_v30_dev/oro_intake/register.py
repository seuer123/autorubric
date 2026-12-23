"""Pre-register ordinary ORO composed-shopping tranche using only previously sealed identity metadata."""
from pathlib import Path
from hashlib import sha256
import json
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V24=EXP/'scale_v24_dev/cross_source/shopping'
ORO=EXP/'scale_v15_dev/oro'
S18=EXP/'scale_v18_dev/oro_prospective'
SEED='oro-v30-ordinary-shopping-20261204-fixed-8'
def load(p):return json.loads(p.read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()
def put(p,d):
 p=HERE/p;p.parent.mkdir(parents=True,exist_ok=True);b=(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==b,p.name
 else:
  tmp=p.with_suffix('.writing');tmp.write_bytes(b);tmp.replace(p)
 return sha256(b).hexdigest()
def hid(t):return sha256((SEED+':'+t).encode()).hexdigest()
def who(w):return {k:w[k] for k in ['episode','agent','agent_version','run_id','models_observed']}
def main():
 prior=load(V24/'roster.json');source=load(ORO/'role_roster.json');s18=load(S18/'roster.json')
 remaining=set(prior['untouched_reserve_ids']); retired=set(source['preassigned_development_tasks'])|{r['task'] for r in s18['tasks']+prior['tasks']}
 assert len(retired)==22 and len(remaining)==27 and not retired&remaining
 assert load(EXP/'scale_v26_dev/formal_supply/previous_inventory.json')['previous_tool_sources']['ORO']['remaining_count']==len(remaining)
 by={r['task']:r for r in source['tasks']}; assert set(by)==remaining|retired
 formal=[]
 for p in (EXP/'formal_v1').rglob('*.json'):
  if p.name not in ('roster.json','queue.json','protocol.json','admission_plan.json'):continue
  b=p.read_bytes()
  if any(t.encode() in b for t in remaining):raise ValueError('Candidate ID overlaps formal registration '+str(p.relative_to(EXP)))
  formal.append(p)
 formal.append(EXP/'scale_v29_dev/formal_design/protocol.json')
 assert not any(t.encode() in formal[-1].read_bytes() for t in remaining)
 ranked=sorted(remaining,key=hid);chosen=ranked[:8]; assert all(t.startswith('TF8-composed-') for t in ranked)
 roles=[{'task':t,'rank_sha256':hid(t),'held_out_query':who(by[t]['held_out_query']),'support_pool':[who(x) for x in by[t]['support_pool']]} for t in chosen]
 assert all(len({tuple(x['models_observed']) for x in r['support_pool']+[r['held_out_query']]})>=4 for r in roles)
 assert all(set(x['models_observed']).isdisjoint(r['held_out_query']['models_observed']) and x['agent']!=r['held_out_query']['agent'] for r in roles for x in r['support_pool'])
 protocol=load(V24/'protocol.json');protocol.update({'scope':'Eight newly development-exposed ORO public shopping tasks drawn before opening role bodies; 19 original structure-only positions stay untouched. Source identifies composed tasks, not independent template families.',
 'sampling':'Rank exactly the 27 previously unused IDs by SHA256(UTF8(seed + colon + task_id)), ascending; first 8, no replacements.','seed':SEED,
 'support_admission':'Reuse v24/v18 task-local exclusion of Query agent id, run episode and canonical observed model. No Query episode in any candidate. Keep only matching authoritative native environment rows, uniquely linked receipts, distinct visible tracks under original 73000 projected UTF-8 byte cap, at least three eligible source candidates and two cross-model+cross-agent pairs. Keep full role/slot attrition. Original three anchored historical roles are preserved if eligible; eligible extra published roles may share models/agents.',
 'reference_input':'Each reference file is for exactly one held-out environment trajectory. Only delivered dialogue, submitted calls, and ID-linked native responses; all original tNNNm/tNNNaJ/tNNNoJ IDs. No official scores, target or hidden product table. Independent readers see their shard only.',
 'attribution':'No archived action is run. Task requests, order, pricing, inventory and claims concern a simulated public store. Preserve recorded user turns and present distinct goal/starter fingerprints. No model calls.'})
 put('protocol.json',protocol);put('roster.json',{'source_order':[r['task'] for r in roles],'tasks':roles,'reference_shards':{'part1':chosen[:4],'part2':chosen[4:]},'remaining_structure_only':ranked[8:],'prior_exposed':sorted(retired),'formal_id_overlaps':[]})
 files=[HERE/'register.py',HERE/'roster.json',HERE/'protocol.json',ORO/'role_roster.json',ORO/'trace_manifest.json',V24/'roster.json',V24/'protocol.json',V24.parent/'registration.lock.json',S18/'roster.json',EXP/'scale_v26_dev/formal_supply/previous_inventory.json']+formal
 lock=put('registration.lock.json',{'files_relative_experiments':{str(x.relative_to(EXP)):sha(x) for x in files}})
 print('registration',lock,[(r['task'],r['held_out_query']['episode']) for r in roles])
if __name__=='__main__':main()
