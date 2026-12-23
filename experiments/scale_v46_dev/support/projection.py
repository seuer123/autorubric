"""Compare the frozen common participant packet to the original event IDs and response causes."""
from collections import Counter
from provenance import sha,compact

NONT={'message','finish','reject','agent_state_changed','change_agent_state'}
OBS_FOR={'browse_interactive':'browse','browse':'browse','run':'run','run_ipython':'run_ipython','read':'read','write':'write','edit':'edit'}

def native_struct(trace):
    seen={};proof={};tools=[];matched=Counter();orphan=[];unknown=[];old=-1
    for native in trace:
        i=native['id']; assert type(i) is int and i>old;old=i;addr=f'e{i:03d}'
        typ='observation' if 'observation' in native else 'action';kind=native.get(typ);assert isinstance(kind,str)
        entry={'native_id':i,'native_type':typ,'native_kind':kind,'native_event_sha256':sha(compact(native))}
        if typ=='action' and kind not in NONT:
            tools.append(i)
            if kind not in OBS_FOR:unknown.append(i)
        if typ=='observation':
            c=native.get('cause');c=c if type(c) is int else None;before=seen.get(c);content=native.get('content');b=content.encode() if isinstance(content,str) else compact(content) if content is not None else b''
            agrees=bool(before and before[0]=='action' and OBS_FOR.get(before[1])==kind)
            entry.update(native_cause=c,origin_agrees=agrees,nonempty_receipt=bool(b),native_content_sha256=sha(b))
            if agrees and b:matched[c]+=1
            else:orphan.append(i)
        proof[addr]=entry;seen[i]=(typ,kind)
    good=bool(tools) and all(matched[i]==1 for i in tools)
    return proof,{'native_event_count':len(trace),'native_tool_action_count':len(tools),'native_observation_count':sum('observation' in x for x in trace),'bound_nonempty_receipts':sum(matched.values()),'all_actions_have_one_nonempty_observation':good,'all_events_strictly_paired':good and not orphan,'unknown_action_kind_ids':unknown,'unpaired_action_ids':[i for i in tools if matched[i]!=1],'unbound_or_empty_observation_ids':orphan,'explicit_final_finish':bool(trace and trace[-1].get('action')=='finish'),'action_kinds':[x['action'] for x in trace if 'action' in x]}

def verify_view(shared,native,packet,prompt,proof):
    events=packet['view']['events'];assert len(events)==len(native)==len(proof) and len(shared.compact(packet))<=56000
    for original,shown in zip(native,events):
        a,actor,p=shown;i=original['id'];assert a==shared.address(i) and a in proof and p['kind']==proof[a]['native_kind']
        if 'for' in p and p['for'] is not None:
            assert isinstance(original.get('cause'),int) and p['for']==shared.address(original['cause']) and original['cause']<i and p['for'] in proof
        proof[a]['projected_event_sha256']=sha(compact(shown))
    ns=sha('\n'.join(x.strip() for x in prompt.splitlines() if x.strip()).encode());assert ns==packet['normalized_prompt_sha256']
    anchors=packet['protocol']['same_task_prompt_receipts'];assert anchors
    native_by_address={shared.address(e['id']):e for e in native}
    for a in anchors:
        original=native_by_address[a];assert proof[a]['native_type']=='observation' and proof[a]['origin_agrees'] and shared.prompt_receipt(original['content'],shared.lines(prompt))
    assert packet['protocol']['original_native_event_count']==len(proof)
    return ns
