"""Deterministic proof of prompt and action bindings; all native records stay in RAM."""
from collections import Counter
import re
from source import source_inventory, sha

def norm(text):
    return '\n'.join(line.strip() for line in text.splitlines() if line.strip())

def summarize(prompt,q,b):
    assert b["Q1"]["decoded_bytes"]<=8*1024*1024
    inv=source_inventory(prompt,q,b)
    byid={e['id']:e for e in q}
    prompt_norm=norm(prompt)
    public_lines=prompt_norm.splitlines()
    candidates=[]
    for id in inv['matched_public_prompt_event_ids']:
        text=byid[id].get('content') or byid[id].get('args',{}).get('content','')
        cleaned=re.sub(r'(?m)^[ \t]*\d+\t','',text)
        lines=norm(cleaned).splitlines()
        for i in range(len(lines)-len(public_lines)+1):
            bounded=lines[i:i+len(public_lines)]
            if bounded==public_lines:
                candidates.append({'event':id,'normalized_sha256':sha('\n'.join(bounded).encode())})
    acts=[e for e in q if 'action' in e]
    obs=[e for e in q if 'observation' in e]
    tools=[e for e in acts if e['action'] not in ('message','finish')]
    compatibility={'run_ipython':'run_ipython','run':'run','browse_interactive':'browse'}
    causes=Counter(e.get('cause') for e in obs)
    matches=[[x['id'],y['id']] for x in tools for y in obs if y.get('cause')==x['id'] and
             compatibility.get(x['action'])==y['observation'] and x['id']<y['id'] and causes[x['id']]==1]
    inv.update(published_prompt_normalized_sha256=sha(prompt_norm.encode()),captured_task_prompt_digests=candidates,
               prompt_normalization='UTF-8 newline-joined nonempty, edge-stripped lines after removing native cat line-number prefix; match bounded consecutive complete lines.',
               action_kinds=[e['action'] for e in acts],action_count=len(acts),observation_count=len(obs),
               tool_action_count=len(tools),unique_compatible_receipt_count=len(matches),
               all_tools_locally_paired=len(tools)==len(matches)==len(obs),compatible_tool_receipt_pairs=matches,
               terminal_finish_ids=[e['id'] for e in acts if e['action']=='finish'],
               last_event_kind=q[-1].get('action',q[-1].get('observation')),last_event_is_observation='observation' in q[-1])
    assert len(candidates)==1 and candidates[0]['normalized_sha256']==inv['published_prompt_normalized_sha256']
    return inv
