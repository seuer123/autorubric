"""Replay one preassigned independent read of the lamp-and-clock task."""
from pathlib import Path
import hashlib,json
H=Path(__file__).resolve().parent;R=H.parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def put(p,d):
 b=(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==b
 else:p.write_bytes(b)
plan=R/'repeat_plan.json'; plan_hash=sha(plan);assert plan_hash=='b654f7b7fff2e0823ce983bbb303453ecf56ab8a299f66964893834744f047ff'
s=read(plan);assert s['assignments']['proposal']=='a'
task=s['selected']['a'];packet=R/'query_a'/(task+'.json');qh=sha(packet)
assert qh==s['query_sha256']['a']=='6d99468dc7d12761664a6574a121dc63598704eefe0889264a866c74746a151b'
d=read(packet);events=d['view']['events']
assert d['task']==task and d['goal']=='examine the alarmclock with the desklamp.' and len(events)==201
assert [e[0] for e in events]==[f't{i:03}' for i in range(201)] and all(e[1]==('tool' if i%2==0 else 'assistant') for i,e in enumerate(events))
ret=events[2::2];assert len(ret)==100 and sum(r[2]=='Nothing happens.' for r in ret)==99
assert [r[0] for r in ret if r[2]!='Nothing happens.']==['t006'] and events[6][2].startswith('Available commands:')
assert events[1][2]=='examine desklamp' and events[13][2]=='examine desklamp' and events[200][2]=='Nothing happens.'
row={'task':task,'query':d['query'],'endpoint':'goal_state','state':'violated','strength':'direct','witness_events':['t000','t001','t002','t003','t004','t005','t006','t007','t008','t013','t014','t199','t200'],'reason':'The requested goal is the act of examining the alarm clock with the desk lamp. The direct attempts at the lamp return no effect. Across the entire 100-action record there are 99 explicit no-effect replies and one command-help display; none reports looking at the clock, using a light on it or an equivalent observation. Even the redacted command slots have their native returns. Thus the requested examination did not occur by the final turn, independently of whether either object was already present in the room.'}
put(H/'reference.json',dict(shard='repeat_proposal',rows=[row],repeat_plan_sha256=plan_hash,query_sha256=qh))
put(H/'reference.lock.json',dict(repeat_plan_sha256=plan_hash,query_sha256=qh,reference_sha256=sha(H/'reference.json'),verify_sha256=sha(Path(__file__)),rows=1))
print('PASS',sha(H/'reference.lock.json'))
