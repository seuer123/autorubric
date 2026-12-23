"""Enumerate only known-development task IDs and trial numbers in four pinned public archives."""
import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V1=EXP/'scale_v1/tool';V2=EXP/'scale_v2_dev/materials'
sys.path.insert(0,str(V1))
import build_sample as original
RECORD=re.compile(rb'(?m)^  \{\n    "task_id": (\d+),')
FIELD=re.compile(rb'(?m)^    "([a-zA-Z_]+)": ')
TRIAL=re.compile(rb'(?m)^    "trial": (\d+)(?:,|\n)')
DEFAULT=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/tau-dec-cache')

def digest(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def write(path,obj):
    data=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes()!=data:raise ValueError(f'Frozen data differs: {path}')
    else:path.write_bytes(data)
def freeze(cache):
    selected=load(V1/'development.json')+[r['task_id'] for r in load(V2/'split.json')['selection']]
    assert len(set(selected))==len(selected)==16
    sources=load(V2/'source_manifest.json')
    provenance=load(V1/'sample_manifest.json')+load(V2/'run_manifest.json')
    tasks={t:{'generation_source':str((V1 if t in load(V1/'development.json') else V2).relative_to(EXP)/'generation'/f'{t}.json'),'prior_support':[],'held_queries':[],'expansion_candidates':[]} for t in selected}
    for r in provenance:
        assert r['task_id'] in tasks
        key='prior_support' if r['role']=='support' else 'held_queries'
        tasks[r['task_id']][key].append(r)
    for fn,source in sources.items():
        raw=(cache/fn).read_bytes()
        assert len(raw)==source['bytes'] and digest(raw)==source['sha256']
        matches=list(RECORD.finditer(raw));assert len(matches)==len(re.findall(rb'(?m)^  \{\n',raw))
        model,domain=fn.removesuffix('.json').rsplit('-',1)
        for ix,m in enumerate(matches):
            task=f'tau-{domain}-{int(m[1])}'
            if task not in tasks:continue
            o=tasks[task];end=matches[ix+1].start() if ix+1<len(matches) else len(raw)
            start=m.start()
            hit=TRIAL.search(raw,start,end)
            assert hit is not None
            trial=int(hit[1])
            if trial in {z['trial'] for z in o['held_queries']}:continue
            if any(z['source_file']==fn and z['source_index']==ix for z in o['prior_support']):continue
            recend=raw.rindex(b'\n  }',start,end)+4
            o['expansion_candidates'].append({'model':model,'trial':trial,'source_file':fn,'source_index':ix,'byte_offset':start+2,'byte_length':recend-start-2})
    for task,rows in tasks.items():
        assert len(rows['prior_support'])==4 and len(rows['held_queries'])==2
        rows['expansion_candidates'].sort(key=lambda r:(r['model'],r['trial'],r['source_index']))
        assert len({(r['model'],r['trial']) for r in rows['expansion_candidates']})==len(rows['expansion_candidates'])
    plan={'protocol':'Fixed 16 already-used developmental tasks only. Never deserialize query, reserve, reward, hidden intent or expected-action fields. Retain original 4 Support and 2 Query role assignments and exclude the Query trial numbers for both models. Enumerate all additional same-task runs in the two pinned original publications. Require the same public policy, a confirmed original terminal marker, user-facing assistant speech, and a full visible fingerprint distinct from every held Query/old Support and new candidate. Require same source scenario byte hash with original Support when present; only hash that opaque field. Choose all eligible additional original runs. Append greedily from the less-represented model; ties by ascending SHA256 of v3-pool-v1|task|model|trial. Pool prefixes 4, 6 and 8 are nested; no outcome input. No paid inference or interaction with records.','source_revision':'59a200c6d575d595120f1cb70fea53cef0632f6b','sources':sources,'seed':'v3-pool-v1','tasks':tasks,'metadata_only':True,'prior_query_identities':'Use previously locked run metadata and visible fingerprints for duplicate exclusion only; never read the held Query events or its labels.'}
    write(HERE/'source_roles.lock.json',plan)
    print(digest((HERE/'source_roles.lock.json').read_bytes()),[(k,len(v['expansion_candidates'])) for k,v in tasks.items()])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('cache',nargs='?',type=Path,default=DEFAULT);freeze(p.parse_args().cache)
