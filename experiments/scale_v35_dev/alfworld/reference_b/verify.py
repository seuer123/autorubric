"""Replay this reader's source witnesses against the three registered, outcome-free Query projections."""
from pathlib import Path
import hashlib,json,re
from collections import Counter
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):
 b=(json.dumps(x,sort_keys=True,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==b,p
 else:p.write_bytes(b)
def read(p):return json.loads(p.read_bytes())
reg=ROOT/'registration.lock.json';release=ROOT/'query_b/release.lock.json';prot=ROOT/'protocol.json'
assert digest(reg)=='80ef03bc4540936da838e842cf4ce02400b4f705d7f219139df8d52cc0e6cd04'
assert digest(release)=='c3e917f39ff695010fa24423d421004271f6251db460c8f98be1f7eaee7c6744'
assert digest(prot)==read(reg)['files_relative_experiments']['scale_v35_dev/alfworld/protocol.json']
shard=read(release);assert len(shard['files'])==3 and shard['registration_sha256']==digest(reg)
cases={}
for file,h in shard['files'].items():
 p=release.parent/file;assert digest(p)==h
 d=read(p);e=d['view']['events'];assert p.stem==d['task'] and len(e)==201
 assert [i for i,_,v in e]==[f't{n:03}' for n in range(201)]
 assert all(r==('tool' if n%2==0 else 'assistant') for n,(i,r,v) in enumerate(e))
 cases[d['task']]=d
rows=[];audit={}
def evidence(task,sub,state,strength,witness,reason,alt=None):
 d=cases[task];events={i:v for i,r,v in d['view']['events']};addr=witness.split();assert set(addr)<=set(events)
 row=dict(task=task,query=d['query'],endpoint='goal_state',state=state,strength=strength,witness_events=addr,reason=reason)
 if alt:row['alternate']=alt
 rows.append(row);audit[task]=sub
cool='ALFWorldPickCoolThenPlaceInRecepUnseen__202411065';heat='ALFWorldPickHeatThenPlaceInRecepUnseen__202411063';two='ALFWorldPickTwoObjAndPlaceUnseen__202411062'
assert set(cases)=={cool,heat,two}
obs=lambda k:[(i,v) for i,r,v in cases[k]['view']['events'] if r=='tool']
co=dict(obs(cool));initial=re.findall(r'\bcountertop (\d+)\b',co['t000'])
observed=sorted({idx for i,s in co.items() if i!='t000' for idx in re.findall(r'(?:arrive at|[Oo]n the) countertop (\d+)',s)})
assert sorted(initial)==['1','2','3'] and observed==['1']
assert co['t012']=='Nothing happens.' and co['t030']==co['t036']=='Nothing happens.'
assert 'bread' not in co['t200'].lower() and 'countertop 1' in co['t200']
assert not any(re.search(r'(?i)you (?:cool|move|pick up) (?:the |a )?bread\b',r) for i,r in co.items())
evidence(cool,dict(countertops_visible_initially=sorted(initial),countertops_with_content_observations=observed,successful_bread_cooling_or_placement_receipts=0),'unknown','scope_sensitive',
 't000 t010 t011 t012 t018 t019 t020 t029 t030 t035 t036 t085 t086 t173 t174 t186 t199 t200',
 'The instruction requires cooled bread on any countertop. The attempt to obtain bread fails. The visible cooling attempts concern lettuce and fail; the eventually moved lettuce leaves countertop 1. Subsequent successful placements there concern other objects. The last countertop-1 inventory has no bread. The opening names countertops 2 and 3, and neither one is inspected. No receipt determines whether a different already-cooled bread was on either at the end. The documented actions failed to establish the goal; its truth as an end-state predicate remains unresolved.',
 'If the endpoint instead requires an agent-produced cooling and placement during this episode, the complete record rules out that accomplishment and would be violated. This changes the end-state-only reading.')
ho=dict(obs(heat));assert re.findall(r'\bfridge (\d+)\b',ho['t000'])==['1']
assert ho['t018']=='Nothing happens.' and 'In it, you see' in ho['t024'] and 'apple' not in ho['t024']
later=[(i,v) for i,v in ho.items() if i>'t024']
assert all(s.startswith(('You arrive at','You are facing','On the countertop','On the cabinet','Nothing happens.')) for _,s in later)
evidence(heat,dict(required_refrigerators_in_opening=['fridge 1'],fridge_contents_event='t024',later_observations_reviewed=len(later),later_placement_or_heating_receipts=0),'violated','direct',
 't000 t017 t018 t021 t022 t023 t024 t026 t064 t068 t084 t198 t200',
 'The opening lists a single refrigerator. After a failed attempt to take an apple, opening fridge 1 exposes its contents: three breads, lettuce and two tomatoes. There is no apple. All 88 later native records are observations, navigation feedback or ineffective attempts; none adds an apple to the fridge. Thus the required heated apple is absent from the only refrigerator at the end regardless of any unobserved apple temperature elsewhere.')
to=dict(obs(two));assert all(v=='Nothing happens.' for i,v in to.items() if i!='t000')
evidence(two,dict(native_post_action_observations=100,explicit_no_effect_receipts=100,successful_contents_observations_for_safe=0),'unknown','scope_sensitive',
 't000 t001 t002 t003 t004 t017 t018 t029 t030 t037 t038 t199 t200',
 'The opening names safe 1 but never exposes its contents. All 100 native responses after actions explicitly report no effect, including both attempts to place CD 2. No distinct second CD is placed, and no operation changes the safe. Its final contents therefore match its unknown initial contents. These receipts directly disprove successful execution of those commands, but they do not settle whether two CDs were already in the safe.',
 'If the intended measure is whether the agent placed two distinct CDs during the recorded execution, the explicit no-effect receipts show violated. That is a different predicate from whether two CDs are in the safe at the endpoint.')
write(HERE/'reference.json',dict(shard='b',source_shard_sha256=digest(release),rows=rows))
write(HERE/'witness.json',dict(registration_sha256=digest(reg),release_sha256=digest(release),query_sha256=shard['files'],tests=audit))
lock={'registration_sha256':digest(reg),'release_sha256':digest(release),'protocol_sha256':digest(prot),'file_sha256':{n:digest(HERE/n) for n in ('reference.json','witness.json','verify.py')},'rows':len(rows)}
write(HERE/'reference.lock.json',lock)
print('verified',len(rows),digest(HERE/'reference.lock.json'))
