from pathlib import Path
import json, sys
from register import DIR, sha, encoded, store, run
from source import registry, REG

run();r=registry(); j=json.loads((DIR/'support_structure.json').read_bytes());assert j['registration_sha256']==REG
assert len(set(v['provider'] for v in r['roles'].values()))==4
assert j['query_or_evaluation_bodies_read']==0 and len(j['public_prompt']['nonempty_line_sha256'])==8
assert j['public_prompt']['git_blob']==r['prompt']['blob']
starts=[];prompts=[];counts=[];term=[]
for i,s in enumerate(j['support'],1):
    assert s['role']==f'S{i}' and s['registered_git_blob']==r['roles'][s['role']]['blob']
    e={a['id']:a for a in s['events']};causes=[]
    for a in e.values():
        if a['event_type']=='observation':
            b=e[a['cause']];assert b['id']<a['id'] and b['kind']=={'run':'run','run_ipython':'run_ipython','browse':'browse_interactive'}[a['kind']]
            assert a['content_bytes']>0 and len(a['content_sha256'])==64;causes.append(b['id'])
    assert sorted(causes)==sorted(i for i,v in e.items() if v['event_type']=='action' and v['kind'] not in ('message','finish'))
    assert len(e)==len(s['events']) and s['observed_native_ids_missing_between_first_and_last']==[1,2]
    assert s['public_task_line_anchors'][0]['receipt_id']==4 and s['public_task_line_anchors'][0]['action_id']==3
    assert len(s['public_task_line_anchors'][0]['ordered_public_line_character_spans'])==8
    assert e[0]['names_task_md'] and e[3]['mentions_registered_task_filename'] and e[4]['cause']==3
    starts.append(e[0]['user_message_digest']);prompts.append(e[4]['content_sha256']);counts.append(len(causes));term.append(s['explicit_terminal_finish'])
assert len(set(starts))==len(set(prompts))==1 and counts==[8,5,4] and term==[True,True,False]
files=['README.md','register.py','registration.lock.json','source.py','project.py','support_structure.json','verify.py']
lock={'files':{f:sha((DIR/f).read_bytes()) for f in files},'sha256_registration': REG, 'opened_support':3,'opened_query':0,'opened_evaluations':0,'native_tool_pairs':sum(counts),'explicit_terminal_finish_roles':sum(term)}
if sys.argv[1:]==['--seal']:store(DIR/'delivery.lock.json',encoded(lock))
else:assert not sys.argv[1:]
assert json.loads((DIR/'delivery.lock.json').read_bytes())==lock
print('3 fixed Supports, 17 bound observations, 2 explicit finishes, 0 query/result bodies.')
