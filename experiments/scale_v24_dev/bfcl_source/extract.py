"""Project the four preregistered lines by validated byte range. No external action or expected-answer reads."""
import ast,hashlib,json,re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request,urlopen
import catalog as c
P=c.HERE
def encoded(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def digest(x):return c.sha(encoded(x))
CREDENTIAL=re.compile(r"(access.?token|token.?type|token.?scope|expires|password|credential|credit.?card|secret|auth|surname|first.name|last.name|user.id|email|phone|address|passport|number.*card)",re.I)
def clean(v):
    if isinstance(v,list):return [clean(w) for w in v]
    if isinstance(v,dict):
        return {k:clean(w) for k,w in v.items() if isinstance(k,str) and len(k)<=100 and not CREDENTIAL.search(k)}
    if isinstance(v,str):
        if CREDENTIAL.search(v) or re.search(r'\b[0-9A-Za-z_-]{25,}\b|\b\d{9,}\b',v):return "[redacted string]"
        return v
    return v
def decode(v):
    if not isinstance(v,str):return v
    for fn in [json.loads,ast.literal_eval]:
        try:return fn(v)
        except (ValueError,TypeError,SyntaxError):pass
    return v
def get_line(archive):
    a,n=archive['row']['record_byte_offset'],archive['row']['record_bytes']
    req=Request(archive['url'],headers={'Range':f'bytes={a}-{a+n-1}','User-Agent':'ordinary-static-BFCL-source-audit'})
    with urlopen(req,timeout=35) as response:
        status=response.status
        if status==206:
            assert response.headers['Content-Range'].startswith('bytes '+str(a)+'-')
            b=response.read(n+1);consumed=len(b)
        else:
            raise RuntimeError('Range server did not return 206; cancel without body to preserve budget')
    assert c.sha(b)==archive['row']['line_sha256']
    return b,consumed,status
def extract(pair):
    arc,fixture=pair;line,n,status=get_line(arc)
    d=c.Document(line);f=d.fields();assert d.scalar(f['id'])=='multi_turn_base_150';log=c.val(d,f,'inference_log')
    states=[];events=[];counts=Counter();roles={'S1':'DeepSeek-V3.2-Exp-FC','S2':'Qwen_Qwen3-32B-FC','S3':'claude-haiku-4-5-20251001-FC','Q1':'gpt-4.1-2025-04-14-FC'}
    slot=next(k for k,v in roles.items() if v==arc['model_mode'])
    for i,part in enumerate(log):
        if isinstance(part,list):
            for j,msg in enumerate(part):
                if msg.get('role')!='state_info':continue
                state=msg['content'];assert isinstance(state,dict)
                states.append({'event':f'L{i}.state{j}','sha256':digest(state),'declared_fields_present_and_identical':sum(k in state and state[k]==v for k,v in fixture.items()),
                    'declared_fields':len(fixture),'budget_limit':clean(state.get('budget_limit'))})
            continue
        begin=part['begin_of_turn_query'];users=[m for m in begin if m.get('role')=='user'] if isinstance(begin,list) else ([begin] if begin.get('role')=='user' else [])
        for j,m in enumerate(users):
            u=m['content']
            if isinstance(u,list) and all(isinstance(x,dict) and isinstance(x.get('text'),str) for x in u):u=''.join(x['text'] for x in u)
            events.append(dict(event=f'L{i}.user{j}',role='user',content_sha256=digest(u)))
        for label,step in part.items():
            if not re.fullmatch(r'step_\d+',label):continue
            pending=[]
            has_tools=any(m.get('role')=='tool' for m in step)
            for j,msg in enumerate(step):
                role=msg.get('role');where=f'L{i}.{label}.{j}';v=msg.get('content')
                if role=='assistant':
                    if isinstance(v,list) and any(isinstance(t,dict) for t in v):
                        for k,item in enumerate(v):
                            if not isinstance(item,dict):continue
                            for name,args in item.items():
                                if not re.fullmatch('[A-Za-z_][A-Za-z_0-9]*',name):continue
                                sub=where+f'.c{k}'
                                events.append(dict(event=sub,role='call',operation=name,args=clean(decode(args))))
                                pending.append((sub,name));counts['calls']+=1
                    elif not has_tools:
                        if isinstance(v,list) and all(isinstance(t,str) for t in v):v=''.join(v)
                        if not isinstance(v,str):continue
                        v=re.sub(r'<think>.*?</think>','',v,flags=re.S).strip()
                        if not v or '<think>' in v:continue
                        safe=clean(v);events.append(dict(event=where,role='assistant',outward_sha256=digest(v),
                                                        text=safe if slot=='Q1' else None));counts['outward']+=1
                elif role=='handler_log' and has_tools and not pending:
                    for k,action in enumerate(msg.get('model_response_decoded',[])):
                        if not isinstance(action,str):continue
                        match=re.match(r'([A-Za-z_][A-Za-z0-9_]*)[(]',action)
                        if not match:continue
                        origin=where+f'.decoded{k}';name=match.group(1)
                        events.append(dict(event=origin,role='call',operation=name,encoding='provider handler decoded'))
                        pending.append((origin,name));counts['calls']+=1
                elif role=='tool':
                    origin=pending.pop(0) if pending else None
                    events.append(dict(event=where,role='tool',call=origin[0] if origin else None,operation=origin[1] if origin else None,
                                       native_id=any(k in msg for k in ['tool_call_id','source_call_id','call_id']),result_sha256=digest(v),
                                       result=clean(decode(v)) if slot=='Q1' else None))
                    counts['tools']+=1;counts['positional_matched']+=origin is not None
            counts['unmatched_calls']+=len(pending)
    return {'role':slot,'source_archive_sha256':arc['archive_sha256'],'git_blob':arc['blob'],'source_url':arc['url'],'record_sha256':c.sha(line),
            'record_byte_offset':arc['row']['record_byte_offset'],'record_bytes':len(line),'range_read_bytes':n,'range_status':status,
            'indexed_class_subset_tasks':len(arc['indexed_class_subset_ids']),'file_fields':arc['row']['top_fields'],'public_events':events,
            'state_snapshots':states,'counts':dict(counts),'observation_scope':'Provider calls and tool responses aligned by recorded order within the same inference step; a native call id is separately flagged.'}
def main():
    a=json.loads((P/'structural_events.json').read_bytes());p=c.PLAN
    b=c.get('https://raw.githubusercontent.com/'+p['catalog_repo']+'/'+p['catalog_ref']+'/'+p['catalog_path'],450000)
    assert c.git(b)==p['catalog_blob'];fixture=None
    for l in b.splitlines():
        d=c.Document(l);f=d.fields()
        if d.scalar(f['id'])!=a['task']:continue
        cfg=c.val(d,f,'initial_config');assert set(cfg)=={'TravelAPI'};fixture=cfg['TravelAPI']
        turns=c.val(d,f,'question');userhashes=[digest(m['content']) for turn in turns for m in turn if m['role']=='user']
        meta={'task':a['task'],'class':'TravelAPI','user_turn_sha256':userhashes,'task_line_sha256':c.sha(l),'initial_config_sha256':digest(fixture),
              'declared_keys':len(fixture),'starting_budget':clean(fixture.get('budget_limit'))}
    assert fixture
    with ThreadPoolExecutor(max_workers=4) as ex:rows=list(ex.map(extract,[(arc,fixture) for arc in a['archives']]))
    for r in rows:
        u=[q['content_sha256'] for q in r['public_events'] if q['role']=='user']
        assert u==userhashes and r['state_snapshots'][0]['declared_fields_present_and_identical']==len(fixture)
    assert len({r['state_snapshots'][0]['sha256'] for r in rows})==1
    c.put('witnesses.json',{'binding':meta,'roles':rows})
    for r in rows:print(r['role'],r['range_status'],r['counts'],r['state_snapshots'][0]['declared_fields_present_and_identical'])
if __name__=='__main__':main()
