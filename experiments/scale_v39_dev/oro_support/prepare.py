"""Prepare the role manifest offline. Execution of the exact designated histories is a separate stage."""
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
PROJECT = EXP.parent
BASE = EXP/'scale_v15_dev/oro'
V30 = EXP/'scale_v30_dev/oro_intake'
INV = EXP/'scale_v36_dev/formal_reserve'
SOURCE = EXP/'scale_v16_dev/oro_study'
IDENTITY = ('episode','agent','agent_version','run_id','models_observed')
SLOTS = ('S01','S02','S03')
COMMON_CAP = 160000

def load(p):
    return json.loads(p.read_bytes())

def hfile(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def wire(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def hashobj(value):
    return hashlib.sha256(wire(value)).hexdigest()

def save(path, value):
    b=(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
    if path.is_file():
        if b!=path.read_bytes():raise ValueError(f'Published bytes changed: {path.name}')
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_bytes(b);tmp.replace(path)

def identity(rec):
    return {k:rec[k] for k in IDENTITY}

def checked_files(root, files):
    for n,v in files.items():
        if hfile(root/n)!=v:raise ValueError('file digest mismatch: '+str(n))

def roster():
    inv_path=INV/'inventory.json'; old=V30/'roster.json'
    checked_files(INV,{'inventory.json':load(INV/'delivery.lock.json')['files']['inventory.json']})
    src=BASE/'role_roster.json';bounds=load(V30/'registration.lock.json')['files_relative_experiments']
    for p in (src,old):
        author=load(V30/'delivery.lock.json')['files']['roster.json'] if p==old else bounds[str(src.relative_to(EXP))]
        assert hfile(p)==author
    rowmeta=load(inv_path)['ORO']; inv={r['task']:r for r in rowmeta['rows']}
    remaining=load(old)['remaining_structure_only']; assert len(remaining)==len(inv)==len(set(remaining))==19 and set(remaining)==set(inv)
    allroles={t['task']:t for t in load(src)['tasks']};out=[]
    for t in remaining:
        row=allroles[t]; group=[identity(x) for x in row['support_pool']]; q=identity(row['held_out_query'])
        assert len(group)==3
        for key in ('episode','agent','models_observed'):
            vals=[v[key] for v in group+[q]];assert len({tuple(x) if isinstance(x,list) else x for x in vals})==4
        assert all(len(v['models_observed'])==1 for v in group+[q])
        out.append({'task':t,'roles':dict(zip(SLOTS,group,strict=True)),'held_out_query_identity_only':q,'source_metadata':inv[t]})
    assert len({v['episode'] for r in out for v in r['roles'].values()})==57
    assert not {r['held_out_query_identity_only']['episode'] for r in out}&{v['episode'] for r in out for v in r['roles'].values()}
    return {'tasks':out,'shared_env_pack_sha256':rowmeta['shared_publisher_env_pack'],
            'bound_inputs':{str(p.relative_to(EXP)):hfile(p) for p in (inv_path,src,old,BASE/'trace_manifest.json',V30/'protocol.json')}}

if __name__=='__main__':
    save(HERE/'roster.json',roster())
    print('Metadata only: 19 tasks, 57 fixed Support identities, 19 held-out identities excluded.')
