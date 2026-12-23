"""Compare raw public environment strings, then inspect only object-specific causal evidence."""
from witness_read import load,HERE,dump,digest
import json,re
def prove(data):
    out={}
    for role,events in data.items():
        first=events[0]; assert first['role']=='environment' and first['is_initial_observation']
        txt=first['content'];goal=re.search(r'(?m)^Your task is to: (.*)$',txt)[1].strip()
        assert goal=='put some book on sidetable.'
        obs=[x for x in events if x['role']=='environment' and x is not first]
        no_op=[x['turn_index'] for x in obs if x['content'].strip()=='Nothing happens.']
        hits=[]
        for j in range(1,len(events)):
            a=events[j-1];r=events[j]
            if a['role']!='agent' or r['role']!='environment':continue
            match=re.fullmatch(r'You move the (book \d+) to the (sidetable \d+)\.',r['content'].strip())
            if match:
                assert a['content'].strip().lstrip('> ').strip()==f'move {match[1]} to {match[2]}'
                hits.append(dict(action_turn=a['turn_index'],native_return_turn=r['turn_index'],object=match[1],receptacle=match[2]))
        first_bad=next((j for j in range(1,len(events)-1) if events[j]['role']=='agent' and re.fullmatch(r'(?:open drawer|examine sidetable) \d+',events[j]['content'].strip()) and events[j+1]['content'].strip()=='Nothing happens.'),None)
        raw_views=[(x['role'],x['content']) for x in events]
        out[role]=dict(initial_sha256=digest(txt.encode()),raw_initial_utf8_bytes=len(txt.encode()),goal_sha256=digest(goal.encode()),goal=goal,post_action_observation_count=len(obs),explicit_no_effect_return_count=len(no_op),first_no_effect_witness=None if first_bad is None else {'action_turn':events[first_bad]['turn_index'],'action':events[first_bad]['content'].strip(),'return_turn':events[first_bad+1]['turn_index'],'native_return':'Nothing happens.'},item_and_target_matched_move_receipts=hits,all_feedback_explicitly_no_effect=len(obs)>0 and len(no_op)==len(obs),raw_action_observation_sequence_sha256=digest(json.dumps(raw_views,ensure_ascii=False,separators=(',',':')).encode()))
    assert len({z['initial_sha256'] for z in out.values()})==1 and len({z['goal_sha256'] for z in out.values()})==1
    assert len({z['raw_action_observation_sequence_sha256'] for z in out.values()})==4
    assert sum(bool(z['item_and_target_matched_move_receipts']) for z in out.values())==3 and out['S2']['all_feedback_explicitly_no_effect']
    dump(HERE/'native_proof.json',out);print([(k,v['initial_sha256'],v['item_and_target_matched_move_receipts'],v['first_no_effect_witness']) for k,v in out.items()])
if __name__=='__main__':load(prove)
