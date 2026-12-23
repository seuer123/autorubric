"""Q-only MCPMark archive reader. Pins documents and messages independently, never executes tool contents."""
import hashlib,json,re,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
HERE=Path(__file__).resolve().parent
STUDY=HERE.parent
EXPS=STUDY.parent.parent
v41=EXPS/'scale_v41_dev'/'intake'
sys.path.insert(0,str(v41))
import project as p
import receipt_adapter as a
sha=lambda b:hashlib.sha256(b).hexdigest()
def load(f):return json.loads(f.read_bytes())
def dump(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
def save(f,b):
    if f.exists():assert f.read_bytes()==b
    else:f.parent.mkdir(exist_ok=True,parents=True);f.write_bytes(b)
    return sha(b)

def prior_allowed():
    v=load(HERE/'protocol.json');f=EXPS/'scale_v46_dev'/'next_reference_path'/'candidates.json'
    assert sha(f.read_bytes())==v['source_index_sha256']
    source=load(f);locs={}
    for i in (0,2,4):
        t=source['tasks'][i];desc=t['definition_files']['description.md'];q=t['roles']['Q1'];key=t['task']
        assert key.startswith('filesystem/') and q['path']==f'verified/trajectories/{q["model"]}/{key}/messages.json'
        assert desc['path']==f'tasks/filesystem/standard/{key.split("/",1)[1].replace("__","/")}/description.md'
        locs[key]={'rank':i+1,'opaque_task':t['opaque_task'],'Q1':(source['source_repository_by_key']['spec'],source['source_revision_by_key']['spec'],q),'prompt':(source['source_repository_by_key']['harness'],source['source_revision_by_key']['harness'],desc)}
    return locs

def lookup_summary(raw):
    # Only public function_call / function_call_output with their argument and returned text.
    return a.narrow_raw(raw)

def fetch(task):
    gate=load(HERE/'access.lock.json');assert sha((HERE/'read_q.py').read_bytes())==gate['reader_code_sha256']
    assert sha((STUDY/gate['root_registration_filename']).read_bytes())==gate['root_registration_sha256']
    assert sha((HERE/'protocol.json').read_bytes())==gate['protocol_sha256']
    loc=prior_allowed()[task]
    desc=p.fetch(loc['prompt']); raw=p.fetch(loc['Q1'])
    text=desc.decode();events,scope=p.project_raw('filesystem',raw,text)
    inputs=lookup_summary(raw)
    by={ev:payload for ev,role,payload in events if role=='tool'}
    for obs,call,kind,args,body in inputs:
        assert by[obs]['for']==call and by[obs]['name']==kind
        if kind=='read_multiple_files':
            sections=a.fs_sections(body,args)
            if sections:by[obs]['native_receipt_supplement']=sections
    stripped=[(x,y,a.sanitize_tree(z)) for x,y,z in events]
    ids={x for x,_,_ in stripped}
    refs={role:{'git_blob':loc[role][2]['git_blob'],'bytes':len(content),'sha256':sha(content),'path':loc[role][2]['path'],'revision':loc[role][1],'repository':loc[role][0]} for role,content in [('Q1',raw),('prompt',desc)]}
    return task,dict(opaque_task=loc['opaque_task'],rank=loc['rank'],task=task,objective=text,safe_events=stripped,scope=scope,native=inputs,bindings=refs)

def gate(rootfilename,digest,registered):
    assert '/' not in rootfilename and rootfilename.endswith('lock.json')
    reg=STUDY/rootfilename
    assert sha(reg.read_bytes())==digest and re.fullmatch('[0-9a-f]{64}',digest)
    old=prior_allowed()
    assert set(registered)==set(old)
    for k,v in old.items():
        assert v['Q1'][2]['git_blob']==registered[k]['query'] and v['prompt'][2]['git_blob']==registered[k]['prompt']
    return save(HERE/'access.lock.json',dump(dict(root_registration_filename=rootfilename,root_registration_sha256=digest,protocol_sha256=sha((HERE/'protocol.json').read_bytes()),reader_code_sha256=sha(Path(__file__).read_bytes()),v41_parser_sha256=sha((v41/'project.py').read_bytes()),v41_supplement_sha256=sha((v41/'receipt_adapter.py').read_bytes()),allowed={k:{'Q1':item['Q1'],'prompt':item['prompt']} for k,item in old.items()})))

def collect():
    with ThreadPoolExecutor(3) as ex:return dict(ex.map(fetch,prior_allowed()))
