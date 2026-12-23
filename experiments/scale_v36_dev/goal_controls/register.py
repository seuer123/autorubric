"""Freeze independent temporal exemplars before writing their public inputs or answers."""
import json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def write(n,v):
    p=HERE/n;b=(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,n
    else:p.write_bytes(b)
def main():
    p=EXP/'scale_v35_dev/alfworld/protocol.json';old=read(p)
    assert old['endpoint']=='goal_state'
    write('protocol.json',{'endpoint':old['endpoint'],'prior_public_domain_policy':old['policy'],'prior_public_policy_sha256':sha(p),'scope':'Independent unit-size synthetic household simulator evidence checks. No natural trajectory access, benchmark reference, method implementation, generator output, model calls or use of the 53 reserve bodies. Each case has one goal_state value. The suite is deliberately mechanism-balanced, not prevalence representative.',
    'independent_reference':'Preserve explicit temporal and object scope in the shopper/household request. Judge an action required during the session by its actual accepted act and observation. Judge a final condition only by resolved end-state evidence, including applicable starting facts, persistent changes and later undo. A no-effect receipt proves that the individual action failed; in a complete session with entirely no-effect replies a required new action never occurred. For a state already possibly true, inspect the opening or later state before deciding. Record positive success if it was already true and no event changed it. For an explicitly identified object distinguish its numbered instance from other instances. Where the request is existential, an eligible alternative instance may suffice.',
    'capture_contract':{'true':'The whole household session is shown through its end. The opening is an observation and can be partial.','false':'The last visible event is the cutoff of an ongoing session. Later actions and state are unresolved; the supplied prefix is complete up to its cutoff.'},
    'states':['satisfied','violated','unknown','not_applicable'],'strength':['direct','scope_sensitive','unavailable'],'labels':'One exclusive state per case. No relevant goal only when explicitly no household activity or terminal condition is assigned. Check unknown rather than attributing missing object state to failure.',
    'fixed_design':['A closed all-no-effect history: ordinary request to examine with a lamp versus an explicit final object/lamp configuration; repeat the same examination request with a prefix cutoff.','A temporary successful placement then a confirmed reversal: at-least-once versus end-of-session goal.','A wrong-numbered mug succeeds: specific instance versus some mug.','Completed examination under a lit lamp followed by switching it off: examination event versus required final lighting.','Known-correct versus known-incorrect opening placement followed by identical no-effect operations.','A complete session with explicitly no assigned activity or state goal.'],'count':12,'signaling':'Case IDs carry no family or outcome names. Preserve public goal and capture_closed identically for all compared methods. A repeat evaluator should receive no answer files or oracle program. Untouched historical outputs remain separate.'})
    write('protocol.lock.json',{'files':{n:sha(HERE/n) for n in ('register.py','protocol.json')}})
if __name__=='__main__':main()
