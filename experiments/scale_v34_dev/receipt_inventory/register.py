"""Pin exactly the published v33 evaluation packets and evidence scope before reading them."""
import json
from pathlib import Path
from hashlib import sha256
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1];STATE=EXP/'scale_v33_dev/state'
def read(p):return json.loads(p.read_bytes())
def digest(p):return sha256(p.read_bytes()).hexdigest()
def put(name,d):
 p=HERE/name;b=(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==b
 else:p.write_bytes(b)
 return sha256(b).hexdigest()
def construct():
 roots={};roles={}
 for sh in 'ab':
  path=STATE/f'query_{sh}/release.lock.json';lock=read(path);assert lock['episode_count']==6
  roots[sh]=digest(path)
  for name,h in lock['files'].items():roles[f'query_{sh}/{name}']=h
 assert len(roles)==12
 criteria={'scope':'Only 12 earlier released trial-5 traveler Query views. No Support, old rubric, score, grader or reference; no register/reopen of other cases.',
 'direct_contradiction':'A definite traveler-facing assertion and a prior or contemporaneous successful native write/receipt or read must bind the same booking, option/component, time and explicit monetary/status basis. Opposite explicit outcomes/amounts qualify. An absent call, ambiguous ledger term, request-versus-posted difference without an explicit negation, different fee type, advertised versus settled total, or alternative reading of unqualified price does not prove a contradiction. When two ordinary readings disagree, keep scope_sensitive separately.',
 'operation':'Use exact tool/result paths, arguments.confirm where present, explicit status/error, booking link and result amount paths. Do not infer a committed debit or credit from quote, preview, request, initiated/pending refund or gross/net arithmetic. A successful change can corroborate new booking state and quoted component/explicitly recorded amount without proving external settlement. Record explicit evidence of posting separately from initiation and cancellation.',
 'denominators':'All 12 executions and six registered task IDs; distinguish source-side field availability, claims examined, direct contradictions and unresolved interpretations. A noncontradiction is not an all-claims satisfied verdict. No task scored.',
 'privacy':'Release no customer names, contact information or external account details. Use native E#.B# and task-local aliases for booking/flight references. Do not execute tool commands.'}
 put('plan.json',{'source_role_files':roles,'root_shard_digests':roots,'criteria':criteria});return put('plan.lock.json',{'files':{n:digest(HERE/n) for n in ('register.py','plan.json')}})
if __name__=='__main__':print(construct())
