"""Read one byte-range-registered household case. Ignore every reward/evaluator field."""
from pathlib import Path
import json,re,sys
from collections import Counter
from urllib.request import Request,urlopen
from inventory import HERE,H,P,Document,save

def read(p):return json.loads((HERE/p).read_bytes())
def packet(role):
    z=read('pilot.lock.json');assert read('inventory.json')['pilot_lock_sha256']==H((HERE/'pilot.lock.json').read_bytes())
    refs=read('source_index.json')['archives'][role];r=z['roles'][role];off=r['offset'];stop=off+r['length']-1
    u=refs['source_url']+f'?download=true&subject_offset={off}'
    req=Request(u,headers={'Range':f'bytes={off}-{stop}','User-Agent':'registered-witness-reader'})
    with urlopen(req,timeout=35) as f:
        assert f.status==206 and f.headers['Content-Range'].startswith(f'bytes {off}-{stop}/')
        line=f.read(r['length']+1)
    assert len(line)==r['length'] and H(line)==r['line_sha256']
    d=Document(line);fields=d.fields();assert d.scalar(fields['env_index'])==z['env_index']
    a,b=fields['task'];assert H(line[a:b])==z['goal_json_sha256']
    return d,fields

def scope():
    d,f=packet('S1');s=d.scalar(f['task'])
    # Source is a public, synthetic product request, never a user account or contact field.
    # Inspect only this frozen Support-side goal; never emit snippets of stored reasoning.
    if re.search(r'\b(?:[\w.+-]+@[\w.-]+\.[a-z]+|https?://)\b',s,re.I):raise ValueError('unexpected identifiers')
    print('selected public product goal:',s[:500])
if __name__=='__main__' and sys.argv[1:] == ['scope']:scope()

def action(s):
    """Parse only explicitly delimited last action. Discard unpublished-thought text and candidate item IDs."""
    tags=Counter(t.lower() for t in re.findall(r'<([a-zA-Z][\w-]{0,18})(?:\s[^>]{0,40})?>',s) if t.lower() in {'think','thought','action','answer','observation','tool_response','tool','assistant','user','environment','system'})
    forms=[('action_tag',r'<action>\s*(search|click)\[([^\]\n]{1,800})\]\s*</action>\s*$'),
           ('answer_tag',r'<answer>\s*(search|click)\[([^\]\n]{1,800})\]\s*</answer>\s*$'),
           ('after_thought',r'</think>\s*(?:Action:\s*)?(search|click)\[([^\]\n]{1,800})\]\s*$'),
           ('last_action',r'(?:^|\n)\s*(?:Action:\s*)?(search|click)\[([^\]\n]{1,800})\]\s*$')]
    for label,regex in forms:
        m=re.search(regex,s,re.I)
        if m:
            op=m.group(1).lower()
            a=m.group(2).strip()
            kind=('search' if op=='search' else 'buy_now' if a.casefold()=='buy now' else
                  'result_item' if re.fullmatch(r'[A-Z0-9]{10}',a,re.I) else 'other_click')
            return kind,label,dict(tags)
    named=re.search(r'<action>\s*(back to search|next page|previous page|prev page)\s*</action>\s*$',s,re.I)
    if named:return 'navigation_menu_text','literal_action_tag',dict(tags)
    return 'unparsed','no_clean_terminal_action',dict(tags)

def one(role):
    z=read('pilot.lock.json');d,f=packet(role);rows=[]
    assert d.scalar(f['env_index'])==53
    for span in d.array(f['steps']):
        sf=d.fields(span[0]);assert set(sf)=={'step','action_text','is_action_valid','reward','done'}
        val=d.scalar(sf['action_text']);kind,form,tags=action(val)
        # No reward/grade/target field enters the projection. Role of free-form action-text remains agent.
        valid=d.scalar(sf['is_action_valid']);done=d.scalar(sf['done'])
        assert type(valid) in (bool,int) and valid in (0,1) and type(done) in (bool,int) and done in (0,1)
        rows.append(dict(step=d.scalar(sf['step']),terminal_action_kind=kind,extraction=form,
                         harness_is_action_valid=bool(valid),harness_done=bool(done),agent_channel_tag_counts=tags))
    assert len(rows)==z['roles'][role]['steps_structural']
    return dict(role=role,source_row_sha256=z['roles'][role]['line_sha256'],episode_id=z['env_index'],
                public_goal_sha256=z['goal_json_sha256'],steps=rows,public_response_fields=[],independent_order_receipt_fields=[])

if __name__=='__main__' and len(sys.argv)==2 and sys.argv[1] in ('support','query'):
    from concurrent.futures import ThreadPoolExecutor
    subset=('S1','S2','S3') if sys.argv[1]=='support' else ('Q1',)
    for role in subset:
        v=one(role)
        folder='support' if role.startswith('S') else 'query'
        save('pilot/'+folder+'/'+role+'.json',v)
        print(role,len(v['steps']), Counter(s['terminal_action_kind'] for s in v['steps']), [(s['step'],s['terminal_action_kind'],s['harness_is_action_valid'],s['harness_done']) for s in v['steps'][-2:]],Counter(k for s in v['steps'] for k in s['agent_channel_tag_counts']),flush=True)
