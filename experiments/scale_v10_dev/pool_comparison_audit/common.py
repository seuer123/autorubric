import ast
import hashlib
import json
from collections import Counter,defaultdict
from pathlib import Path
OUT=Path(__file__).resolve().parent
RUN=OUT.parent/'pool_comparison';SRC=OUT.parent/'raw_projection_audit';EXP=OUT.parents[1];REPO=EXP.parent
FORM=EXP/'formal_v1/tool/materials';REF=FORM.parent/'reference/study'
ARMS=['base_coverage','expanded_coverage','base_policy','expanded_policy','expanded_random']
PAIRS=[('expanded_policy','expanded_coverage'),('expanded_policy','base_policy'),('expanded_coverage','base_coverage'),('base_policy','base_coverage'),('expanded_policy','expanded_random'),('expanded_policy','base_coverage')]
def read(p):return json.loads(p.read_bytes())
def packed(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def sha(b):return hashlib.sha256(b).hexdigest()
def key(x):return sha(packed(x).encode())
def h(p):return sha(p.read_bytes())
def save(n,x):
    p=OUT/n;b=(json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,n
    else:p.write_bytes(b)
def lock(p,base):
    for n,d in read(p)['files'].items():
        f=(base/n).resolve();assert f.is_relative_to(base) and h(f)==d,n
    return h(p)
def source(p,names):
    vals={}
    def parse(node):
        if isinstance(node,ast.Constant) and isinstance(node.value,str):return node.value
        if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Add):return parse(node.left)+parse(node.right)
        if isinstance(node,ast.Name):return vals[node.id]
        raise ValueError
    for n in ast.parse(p.read_bytes()).body:
        if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name):
            try:vals[n.targets[0].id]=parse(n.value)
            except (ValueError,KeyError):pass
    return [vals[i] for i in names]
def display(r,alias):
    lookup={};rows=[]
    for j,x in enumerate(r['events'],1):
        ref='v%03d'%j;lookup[ref]=x['id'];obj={k:v for k,v in x.items() if k not in ('id','role')};val=obj['text'] if set(obj)=={'text'} else packed(obj)
        rows.append([ref,x['role'],val])
    assert len(lookup)==len(set(lookup.values()))
    return {'id':alias,'events':rows},lookup
def checked_input(ph,p):
    i=key(p);f=RUN/(ph+'_inputs')/(i+'.json')
    n=len((p['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in p.items() if k!='instruction'})+'\n</protocol_data>').encode())
    stat=read(RUN/'preflight'/ph/(i+'.json'))
    assert stat=={'phase':ph,'packet_sha256':i,'prompt_utf8_bytes':n,'limit_bytes':160000,'status':'oversize' if n>160000 else 'eligible'}
    if stat['status']=='eligible': assert packed(read(f))==packed(p)
    else:assert not f.exists()
    assert read(RUN/'lineage'/ph/(i+'.json'))=={'origin':'new','phase':ph,'id':i}
    return i
def gate():
    if not all((RUN/(p+'.lock.json')).is_file() for p in ('predictions','analysis')):
        raise SystemExit('Waiting for both immutable result locks. No Query, predictions or historical labels were opened.')
    for p in ('method','design','generation','evaluation_inputs','predictions','analysis'):lock(RUN/(p+'.lock.json'),REPO)
