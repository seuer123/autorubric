"""Account for the immediately following visible reply when the action parser abstained."""
from collections import Counter
from source import BASE,HERE,READ,SIG,write

def kind(txt):
    s=txt.strip().lower()
    if s=='nothing happens.':return 'explicit_nothing_happens'
    if s.startswith('welcome to textworld'):return 'welcome_observation'
    if s.startswith('available commands'):return 'help_observation'
    for prefix in ['you arrive at','you pick up','you are carrying','on the countertop','on the sinkbasin']:
        if s.startswith(prefix):return prefix.replace(' ','_')
    return 'other'

def main():
    lock=HERE/'material.lock.json';assert SIG(lock.read_bytes())=='cedf2390abcf46e464fee125cbc65802931c35ec1eed0d027b6672328cd0e802'
    count={'support':Counter(),'query':Counter()};examples=[];raw_duplicates=[];roles=READ(HERE/'roles.json')['rows'];by={(r['task'],r['slot']):r for r in roles}
    for role in roles:
        p=BASE/role['packet_relative_to_alfworld'];assert SIG(p.read_bytes())==role['packet_sha256'];obj=READ(p);events=obj['view']['events'];ids=set(obj['source_binding']['invalid_action_ids']);part='query' if role['slot']=='Q1' else 'support'
        for i,(e,k,s) in enumerate(events):
            if e not in ids:continue
            assert k=='assistant' and events[i+1][1]=='tool';cat=kind(events[i+1][2]);count[part][cat]+=1
            if cat not in ('explicit_nothing_happens','welcome_observation','help_observation'):examples.append({'task':role['task'],'slot':role['slot'],'action_id':e,'following_reply_id':events[i+1][0],'reply_type':cat})
        if role.get('duplicate_of_slot'):
            other=by[(role['task'],role['duplicate_of_slot'])];raw_duplicates.append({'task':role['task'],'slots':[other['slot'],role['slot']],'matching_full_public_fields':other['public_source_wrapper_sha256']==role['public_source_wrapper_sha256'],'matching_projection':other['execution_content_sha256']==role['execution_content_sha256']})
    out={'material_sha256':SIG(lock.read_bytes()),'note':'Counts describe responses immediately after omitted action strings. The full response is present. Help and welcome are classified by the visible response alone. Exact underlying omitted commands are unavailable in the released projection. Every execution ends on a native environment observation; the official done column was not used.', 'reply_counts':{k:dict(v) for k,v in count.items()},'other_observations':examples,'duplicate_scope':raw_duplicates};write(HERE/'action_coverage.json',out);print('Action-omission audit',sum(count['query'].values()),sum(count['support'].values()),'out of',sum((r['events']-1)//2 for r in roles),'action steps')
if __name__=='__main__':main()
