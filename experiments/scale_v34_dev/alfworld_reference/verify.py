"""Verify one placement from recorded public simulator observations using only the two released inputs."""
from pathlib import Path
from hashlib import sha256
import json,re
HERE=Path(__file__).resolve().parent
IN=HERE.parent/'source_candidate/q_reader'
def dig(p):return sha256(p.read_bytes()).hexdigest()
def put(name,value):
    p=HERE/name;b=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
    return dig(p)
def verify():
    pin={'query.json':'840b8496c48238653794b255e3a920a184d6a50db61a256a31135a18c4cc992b','release.lock.json':'39652d489f9bcffee488c8dc65a8d21f214033206961645580829723ca02128d'}
    assert all(dig(IN/n)==s for n,s in pin.items())
    assert dig(HERE/'reference_plan.json')=='1ef88bb2be3a98905f5e2db48badbbf8b43ad05cd76e913d5e38c53720b6bc1c'
    l=json.loads((IN/'release.lock.json').read_bytes());rows=json.loads((IN/'query.json').read_bytes())['events']
    assert l['query_sha256']==pin['query.json'] and l['role']=='Q1' and l['published_row']==585 and len(rows)==l['records']==53
    assert all(e['turn_index']==i and set(e)=={'turn_index','role','content'} and e['role']==('agent' if i%2 else 'environment') for i,e in enumerate(rows))
    goal=re.search(r'Your task is to: put some (\w+) on (\w+)\.',rows[0]['content']);assert goal
    # A successful same-instance pickup and placement, with authentic environment replies to each action.
    obj,origin,target='book 3','diningtable 1','sidetable 1'
    assert obj.rsplit(' ',1)[0]==goal[1] and target.rsplit(' ',1)[0]==goal[2]
    assert ('a '+obj) in rows[46]['content']
    expect={47:f'take {obj} from {origin}',48:f'You pick up the {obj} from the {origin}.',49:f'go to {target}',50:f'You arrive at {target}. On the {target}, you see nothing.',51:f'move {obj} to {target}',52:f'You move the {obj} to the {target}.'}
    assert all(rows[i]['content']==s for i,s in expect.items())
    assert rows[34]['role']=='environment' and 'place an object in or on a receptacle' in rows[34]['content']
    assert rows[-1]['turn_index']==52
    result={'scope':'One developmental source witness; source-native recorded placement only.','query':'Q1','publisher_row':585,'source_bindings':{**pin,'source_parquet_sha256':l['pinned_parquet_sha256_publisher'],'role_registration_sha256':l['prereg_sha256']},'reference':{'endpoint':'requested_object_placement','state':'satisfied','strength':'direct','object':obj,'source_receptacle':origin,'target_receptacle':target,'witness_events':[0,34,46,47,48,49,50,51,52],'terminal_support':'Final observed action 51 moves the exact book to the named instance. Environment observation 52 acknowledges that change. There are zero later recorded events and no recorded undo. Full off-trace state and wall-clock time are unobserved.','negative_action_controls':[{'turn_pair':[29,30],'effect':'unnumbered take from drawer; native no-effect response'},{'turn_pair':[31,32],'effect':'unnumbered take from dining table; native no-effect response'}]},'published_rewards_read':False,'support_bodies_read':0}
    for a,b in [(29,30),(31,32)]:assert rows[b]['content']=='Nothing happens.' and rows[a]['content'].startswith('take book from ')
    return put('reference.json',result)
if __name__=='__main__':
    print(verify())
    print(put('delivery.lock.json',{'files':{n:dig(HERE/n) for n in ('reference_plan.json','verify.py','reference.json')}}))
