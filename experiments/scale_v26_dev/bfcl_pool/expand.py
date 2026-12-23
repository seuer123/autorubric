"""Bind four fixed Support roles to the previously admitted public BFCL task/start."""
import hashlib
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
OLD=EXP/'scale_v25_dev/bfcl_batch'
META=EXP/'scale_v25_dev/bfcl_pool_metadata'
STAGE=HERE/'.stage'
sys.dont_write_bytecode=True
sys.path.insert(0,str(OLD))
import ingest,project,sources
sys.path.insert(0,str(OLD/'v2'))
import build as v2
from register import read,hashfile
from sources import sha,digest
from project import unstage
MODELS={'S4':'Cohere','S5':'Google','S6':'Meta','S7':'Mistral'}
def save(path,v):
    dest=HERE/path;dest.parent.mkdir(parents=True,exist_ok=True)
    b=(json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
    if dest.exists():assert dest.read_bytes()==b,dest
    else:
        tmp=dest.with_suffix('.writing');tmp.write_bytes(b);os.replace(tmp,dest)
    return sha(b)
def register():
    assert hashfile(OLD/'v2/material.lock.json')=='8ed9832e4cce0bf950c63d9234d9479f34401b7e5262517fc3b4c11c4816e994'
    assert hashfile(META/'delivery.lock.json')=='eeddefd6e4e35a5802a2b95bdfb5ca75aa98c05db1cac7dc521f787ccc9b2b09'
    ars=read(META/'results.json')['archives'];old=read(OLD/'v2/admission.json')['rows'];sources={}
    for slot,fam in MODELS.items():
        a=next(r for r in ars if r['family']==fam)
        assert set(a['matched_ids'])=={t['task'] for t in old} and all(n==1 for n in a['counts'].values())
        sources[slot]={k:a[k] for k in ['model','family','url','path','sha1_git_blob','archive_sha256','bytes','row_start_offsets']}
    tasks=[]
    for r in old:
        tid=r['task'];assert r['admitted']
        tasks.append({'task':tid,'previously_reviewed':r['previously_reviewed'],'classes':r['classes'],'original_native_start_sha256':r['roles']['S1']['checks']['native_initial_sha256'],'original_task_sha256':hashfile(OLD/'v2/tasks'/(tid+'.json'))})
    save('roster.json',{'tasks':tasks,'roles':sources,'existing_role_models':read(OLD/'v2/roster.json')['role_models']})
    save('protocol.json',{'scope':'Extend only the 28 registered public BFCL simulator cases. Read only listed episode positions, public card and native allowed fields. No Query raw bodies, labels, scores, oracle or external actions; never execute submitted code. No post hoc substitution.',
                          'gate':'Require the same full initial-state digest as the prior four-role lock, each public user turn, declared fixture fields and class keys, actual outward or operational evidence, decodable and matching receipts. Native missing, partial or ambiguous record remains an explicit failed role. Lack of actions alone does not disqualify a complete dialogue.',
                          'privacy':'Use task-scoped existing v25/v2 aliases plus primary handoff date normalizer, frozen pre-model. Alias only explicit private birth dates based on source, no travel or transaction date shifting. Do not infer equality for ambiguous representations. Keep same Query identities and existing source references. Common date overlay belongs to scale_v26_dev/bfcl_projection.',
                          'exposure':'All 28 task IDs previously exposed. Archive IDs and byte offsets publicly checked in v25; these four roles previously inspected only at metadata level. Candidate content cannot create additional tasks.',
                          'cost':'No model calls. One transfer of the four whole fixed files for strong hash binding; decode only 112 pre-specified exact rows, discard other payload as opaque; independently reacquire the registered official public task catalog once.'})
    save('registration.lock.json',{'files':{x:hashfile(HERE/x) for x in ['roster.json','protocol.json']},'v25_material_sha256':hashfile(OLD/'v2/material.lock.json'),'archive_index_sha256':hashfile(META/'delivery.lock.json')})
def read_one(slot_item):
    slot,a=slot_item
    data=sources.get(a['url'],a['bytes'],a['sha1_git_blob']);assert sha(data)==a['archive_sha256']
    disk=STAGE/slot;disk.mkdir(exist_ok=True)
    good=Counter();issues={}
    for tid,positions in a['row_start_offsets'].items():
        assert len(positions)==1;off=positions[0]
        assert off==0 or data[off-1:off]==b'\n'
        end=data.find(b'\n',off);end=end+1 if end>=0 else len(data)
        line=data[off:end];d=sources.Document(line);f=d.fields();assert d.scalar(f['id'])==tid
        src=dict(model=a['model'],url=a['url'],git_blob=a['sha1_git_blob'],archive_sha256=a['archive_sha256'],archive_bytes=len(data),offset=off,length=len(line),line_sha256=sha(line))
        try:
            logs=ingest.native(d,f['inference_log']) if 'inference_log' in f else []
        except (TypeError,KeyError,ValueError) as ex:
            logs=[];issues[tid]=type(ex).__name__
        ingest.put_private(disk/(tid+'.gz'),{'source':src,'log':logs})
        good[tid]+=1
    return {'slot':slot,'bytes':len(data),'archive_sha256':sha(data),'line_counts':good,'initial_decoder_exception':issues}
def acquire():
    reg=read(HERE/'registration.lock.json')
    assert all(hashfile(HERE/k)==s for k,s in reg['files'].items())
    STAGE.mkdir(mode=0o700,exist_ok=True)
    card,c=sources.get_catalog();ingest.put_private(STAGE/'catalog.gz',card)
    roster=read(HERE/'roster.json')
    assert set(card)=={t['task'] for t in roster['tasks']} and all(v['status']=='ordinary_simulation' for v in card.values())
    with ThreadPoolExecutor(max_workers=4) as p:rows=list(p.map(read_one,roster['roles'].items()))
    save('source_index.json',{'catalog':c,'archives':rows});print([(r['slot'],sum(r['line_counts'].values()),r['initial_decoder_exception']) for r in rows])
if __name__=='__main__':{'register':register,'acquire':acquire}[sys.argv[1]]()
