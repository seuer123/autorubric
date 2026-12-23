"""Six allowlisted Git objects; retain only nonidentifying structural evidence. No tool execution."""
import hashlib
import importlib.util
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
EXP=HERE.parents[2]
V46=EXP/'scale_v46_dev/next_reference_path'
SOURCE=EXP/'scale_v41_dev/intake/project.py'
BASE_LOCK='abc825fd664ef341a33819bd8a5d420a9dedd3b115696cd14eada623cfccdb5f'
PARSER_SHA='cbf5ef8281857c7083fa43965b7153c40480d2c44f1ca982cd39ab5f3ae592a4'
IDS=['m-a8255ae357baa39210','m-82235ef07ec3e45227','m-afd625b79f3e58be11']

def h(b):
    return hashlib.sha256(b).hexdigest()

def check(path,digest):
    b=path.read_bytes()
    assert h(b)==digest,path
    return b

def put(path,value):
    data=(json.dumps(value,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
    if path.exists():
        assert data==path.read_bytes(),path
    else:
        with path.open('xb') as f:
            f.write(data)

def parser():
    check(SOURCE,PARSER_SHA)
    s=importlib.util.spec_from_file_location('trusted_v41_passive',SOURCE)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
    return m

def assigned():
    frozen=json.loads(check(V46/'candidates.lock.json',BASE_LOCK))
    index=json.loads(check(V46/'candidates.json',frozen['files']['candidates.json']))
    rows=index['tasks'][1::2]
    assert [r['opaque_task'] for r in rows]==IDS
    return index,rows

def collect_one(p,index,r):
    d=r['definition_files']['description.md'];q=r['roles']['Q1']
    assert d['source']=='harness' and d['path'].endswith('/description.md')
    assert q['path']==f"verified/trajectories/{q['model']}/{r['task']}/messages.json"
    def get(entry,which):
        return p.fetch((index['source_repository_by_key'][which],index['source_revision_by_key'][which],entry))
    desc=get(d,'harness');raw=get(q,'spec')
    prefix=p.pos(raw,0)
    if raw[prefix]==123:prefix=p.members(raw,prefix)['messages'][0]
    calls={};seen=set();events=[]
    for n,(i,_) in enumerate(p.array(raw,prefix)):
        m=p.members(raw,i);typ=p.val(raw,m,'type');role=p.val(raw,m,'role');eid=f'm{n:03d}'
        if role=='user' and 'content' in m:
            tx=p.public_text(raw,m['content'],('text','input_text'))
            assert tx.strip().startswith(desc.decode().strip())
            events.append((eid,'user',h(tx.strip().encode())))
        elif typ=='function_call':
            cid=p.val(raw,m,'call_id');op=p.val(raw,m,'name');args=p.parse_text(p.val(raw,m,'arguments',{}))
            assert cid and cid not in calls and isinstance(args,dict)
            calls[cid]=(eid,op,args)
            events.append((eid,'call',op,args))
        elif typ=='function_call_output':
            cid=p.val(raw,m,'call_id');assert cid in calls and cid not in seen
            seen.add(cid);origin,op,args=calls[cid];flag,data=p.transport(p.val(raw,m,'output'))
            events.append((eid,'tool',origin,op,flag,data))
        elif role=='assistant' and typ in ('message',None) and 'content' in m:
            txt=p.public_text(raw,m['content'],('text','output_text'))
            if txt:events.append((eid,'assistant',txt))
    assert any(e[1]=='user' for e in events)
    att={'task':r['task'],'opaque_task':r['opaque_task'],'query':'Q1','provider':q['provider'],'model':q['model'],
         'query_git_blob':q['git_blob'],'prompt_git_blob':d['git_blob'],'query_sha256':h(raw),'prompt_sha256':h(desc),
         'query_bytes':len(raw),'prompt_bytes':len(desc),'public_prompt_readback':True,'source_event_ids':[e[0] for e in events],
         'user_prompt_hashes':[e[2] for e in events if e[1]=='user'],'tool_calls':len(calls),'paired_receipts':len(seen),
         'unpaired_call_ids':[v[0] for key,v in calls.items() if key not in seen],
         'public_assistant_events':[e[0] for e in events if e[1]=='assistant'],
         'last_public_event':[events[-1][0],events[-1][1]]}
    return desc.decode(),events,att

def start(expected):
    lock=json.loads(check(ROOT/'registration.lock.json',expected))
    reg=json.loads(check(ROOT/'registration.json',lock['files']['registration.json']))
    index,rows=assigned();p=parser()
    assigned_reg=[r for r in reg['tasks'] if r['reader']=='reader_b']
    assert [r['rank'] for r in assigned_reg]==[2,4,6]
    def check_loc(old,new,which):
        assert all(new[k]==v for k,v in old.items())
        assert new['repository']==index['source_repository_by_key'][which] and new['revision']==index['source_revision_by_key'][which]
    observations={}
    for r,rr in zip(rows,assigned_reg,strict=True):
        assert (r['task'],r['opaque_task'])==(rr['task'],rr['opaque_task'])
        check_loc(r['roles']['Q1'],rr['roles']['Q1'],'spec')
        check_loc(r['definition_files']['description.md'],rr['prompt'],'harness')
        observations[rr['rank']]=collect_one(p,index,r)
    put(HERE/'material.json',{'registration_sha256':expected,'rows':[v[2] for v in observations.values()]})
    names=['material.json','reader_protocol.json','intake.py']
    put(HERE/'material.lock.json',{'files':{n:h((HERE/n).read_bytes()) for n in names},'registration_sha256':expected})
    return observations
