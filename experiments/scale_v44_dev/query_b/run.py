"""Verify and pack the five fixed historical Query roles. No task actions or models run."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import importlib.util
import json
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
REG='1bc7b685e4206d60ce191538befd10efa563c063809f8359306e2bb1eaca8fdf'
CODE='4570e5f5c1946601f2a5cd6eafed511561ef388eeb5b961732dca8428b232b6f'
TASKS={'admin-mass-forms-filling','ds-calculate-spreadsheet-stats','pm-schedule-meeting-2','pm-create-channel-message-medium','pm-create-plane-issue'}
sha=lambda b:hashlib.sha256(b).hexdigest()
def checked(ok,reason):
    if not ok:raise ValueError(reason)
def read(p):return json.loads(p.read_bytes())
def write_bytes(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():checked(p.read_bytes()==b,'refusing to overwrite existing contents')
    else:
        with p.open('xb') as q:q.write(b)
def write(p,x):write_bytes(p,(json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode())
def shared():
    path=ROOT/'archive_view.py';checked(sha(path.read_bytes())==CODE and sha((ROOT/'registration.lock.json').read_bytes())==REG,'registration or code differs')
    spec=importlib.util.spec_from_file_location('locked_tac_archive_view',path)
    a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a);return a
def single(a,entry):
    t,s,p,q=entry
    assert t in TASKS and s=='Q1' and q['source_role']=='Q1'
    prompt,ps=a.source(p,'prompt',t);events,qs=a.source(q,'trace',t)
    view=a.project(t,s,prompt,events);encoded=a.compact(view)
    checked(len(encoded)<=56_000,'shared view exceeds cap')
    result=view['view']['events'];ids=[a.address(ev['id']) for ev in events]
    checked(ids==[v[0] for v in result] and len(set(ids))==len(events),'ordered native addresses changed')
    pairs={a.address(ev['id']):a.address(ev['cause']) for ev in events if 'observation' in ev}
    actual={ident:payload.get('for') for ident,actor,payload in result if actor=='tool'}
    checked(actual==pairs and len(set(actual.values()))==len(actual),'lost or ambiguous native receipt')
    checks={'native_ids':ids,'exact_original_address_sequence':True,'originating_calls':actual,'all_native_receipts_bound':True,'source_receipts':{'prompt':ps,'query':qs},'objective_source_nonempty_lines_sha256':view['normalized_prompt_sha256'],'same_task_prompt_receipts':view['protocol']['same_task_prompt_receipts'],'explicit_finish':events[-1].get('action')=='finish','fully_retained_payload_event_ids':[i for i,_,v in result if not(v.get('partial') or v.get('omitted_bytes') or v.get('registered_task_readback'))],'clipped_event_ids':[i for i,_,v in result if v.get('partial') or v.get('omitted_bytes')]}
    pkt=HERE/'packets'/t/'Q1.json'; proof=HERE/'proofs'/(t+'.json')
    write_bytes(pkt,encoded);write(proof,checks)
    return {'task':t,'slot':s,'source_role':q['source_role'],'packet':str(pkt.relative_to(ROOT)),'proof':str(proof.relative_to(ROOT)),'prompt_git_blob':ps['blob'],'source_git_blob':qs['blob'],'source_sha256':qs['source_sha256'],'prompt_sha256':ps['source_sha256'],'objective_sha256':view['normalized_prompt_sha256'],'visible_objective_sha256':sha(view['objective'].encode()),'packet_sha256':sha(encoded),'compact_bytes':len(encoded),'event_count':len(events),'native_receipts':len(actual),'clipped_payloads':view['protocol']['clipped_payloads'],'status':'ready'}
def main():
    a=shared();entries=a.lane('query_b',REG)
    checked(len(entries)==5 and {t for t,s,p,q in entries}==TASKS,'assignment changed')
    with ThreadPoolExecutor(max_workers=4) as pool:
        mapping=[(e,pool.submit(single,a,e)) for e in entries];rows=[]
        for e,f in mapping:
            try: rows.append(f.result())
            except Exception as exc:
                rows.append({'task':e[0],'slot':e[1],'source_role':e[3]['source_role'],'status':'unavailable','technical_error_class':type(exc).__name__})
    write(HERE/'manifest.json',{'registration_sha256':REG,'common_projection_sha256':CODE,'rows':rows})
    files=[HERE/'manifest.json',Path(__file__).resolve()]
    for row in rows:
        if row['status']=='ready':files.extend([ROOT/row['packet'],ROOT/row['proof']])
    write(HERE/'delivery.lock.json',{'files':{str(p.relative_to(HERE)):sha(p.read_bytes()) for p in files},'registration_sha256':REG,'lane':'query_b','planned':5,'ready':sum(r['status']=='ready' for r in rows)})
    for row in rows:print(row['task'],row['status'],row.get('event_count'),row.get('compact_bytes'),row.get('clipped_payloads'))
    print('lock',sha((HERE/'delivery.lock.json').read_bytes()))
def verify():
    a=shared();d=read(HERE/'delivery.lock.json');checked(d['registration_sha256']==REG,'different registration')
    for k,v in d['files'].items():checked(sha((HERE/k).read_bytes())==v,'file mismatch')
    rows=read(HERE/'manifest.json')['rows'];checked(len(rows)==5 and {v['task'] for v in rows}==TASKS,'missing planned task')
    for row in rows:
        if row['status']!='ready':continue
        pkt=read(ROOT/row['packet']);p=read(ROOT/row['proof']);checked(len(a.compact(pkt))==row['compact_bytes']<=56000,'serialization size differs')
        ev=pkt['view']['events'];checked([e[0] for e in ev]==p['native_ids'] and len(ev)==row['event_count'],'event sequence differs')
        checked({i:x['for'] for i,r,x in ev if r=='tool'}==p['originating_calls'],'receipt map differs')
    print('Verified registered lane, byte bounds, packet provenance, addresses and paired observations.')
if __name__=='__main__':
    verify() if '--verify' in sys.argv else main()
