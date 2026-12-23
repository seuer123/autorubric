"""Q-only source gate and validation shared by the v44 A lane."""
import hashlib
import json
import re
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
TASKS=('admin-ask-for-meeting-feedback','pm-schedule-meeting-1','admin-make-spreadsheet')
V43_SHA='cb1b0bb6c1a8eb61e2ea8b44e459aa1ceacf78ebafc80c0a536efd01db94a3b4'
CAP=56000
def sha(b):return hashlib.sha256(b).hexdigest()
def read(path):return json.loads(path.read_bytes())
def save(path,obj):
    data=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    if path.exists():
        assert path.read_bytes()==data,path
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    return sha(data)
def object_locators():
    root=ROOT.parent/'scale_v43_dev'
    lock=(root/'registration.lock.json').read_bytes()
    assert sha(lock)==V43_SHA
    manifest=(root/'manifest.json').read_bytes()
    assert sha(manifest)==json.loads(lock)['files']['manifest.json']
    records={t['task']:t for t in json.loads(manifest)['tasks'] if t['task'] in TASKS}
    assert len(records)==len(TASKS) and all(t['reader']=='reader_a' for t in records.values())
    return {t:{role:{k:obj[k] for k in ('repository','revision','path','blob','size')} for role,obj in
                   [('prompt',records[t]['prompt']),('Q1',records[t]['roles']['Q1'])]} for t in TASKS}
def verify_source_ids(events):
    ids=[e['id'] for e in events]
    assert len(ids)==len(set(ids)) and ids==sorted(ids)
    id_map={e['id']:e for e in events}
    action_map={'run_ipython':'run_ipython','run':'run','browse_interactive':'browse'}
    valid={}
    for e in events:
        if not e.get('observation'):continue
        parent=id_map.get(e.get('cause'))
        if parent is not None and parent['id']<e['id'] and action_map.get(parent.get('action'))==e['observation']:
            assert parent['id'] not in valid
            valid[parent['id']]=e['id']
    return ids,valid

def handle(views,assignment,expected):
    task,slot,ploc,tloc=assignment
    assert task in TASKS and slot=='Q1'
    for key,loc in [('prompt',ploc),('Q1',tloc)]:
        assert {k:loc[k] for k in expected[task][key]}==expected[task][key]
    prompt,pbind=views.source(ploc,'prompt',task)
    q,qbind=views.source(tloc,'trace',task)
    ids,pairs=verify_source_ids(q)
    packet=views.project(task,slot,prompt,q)
    content=views.compact(packet)
    assert len(content)<=CAP
    ev=packet['view']['events']; assert [a[0] for a in ev]==[views.address(i) for i in ids]
    assert packet['slot']==slot and packet['task']==task
    projected_pairs={row[2]['for']:row[0] for row in ev if row[1]=='tool'}
    assert len(projected_pairs)==sum(e[1]=='tool' for e in ev)==len(pairs)
    assert projected_pairs=={views.address(a):views.address(b) for a,b in pairs.items()}
    clipped=[r[0] for r in ev if r[2].get('partial') or r[2].get('omitted_bytes')]
    assert len(clipped)==packet['protocol']['clipped_payloads']
    anchors=packet['protocol']['same_task_prompt_receipts']
    assert anchors and all(next(row[2] for row in ev if row[0]==a)['registered_task_readback']==packet['normalized_prompt_sha256'] for a in anchors)
    path=HERE/'packets'/f'{task}.json';path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():assert path.read_bytes()==content
    else:path.write_bytes(content)
    proof_path=HERE/'source_proofs'/f'{task}.json'
    save(proof_path,dict(task=task,slot=slot,prompt=pbind,Q1=qbind,
         native_tool_pairs={views.address(a):views.address(b) for a,b in pairs.items()},clipped_event_ids=clipped))
    return dict(task=task,slot=slot,source_role='Q1',packet=str(path.relative_to(ROOT)),objective_sha256=packet['normalized_prompt_sha256'],
                objective_text_sha256=sha(packet['objective'].encode()),prompt_git_blob=pbind['blob'],source_git_blob=qbind['blob'],
                source_sha256=qbind['source_sha256'],packet_sha256=sha(content),compact_bytes=len(content),event_count=len(ev),
                clipped_payloads=len(clipped),source_proof=str(proof_path.relative_to(ROOT)),source_proof_sha256=sha(proof_path.read_bytes()),
                native_tool_receipt_pairs=len(pairs),objective_receipts=anchors)

def run(reg_sha,projection_sha):
    import sys
    from concurrent.futures import ThreadPoolExecutor
    assert re.fullmatch('[0-9a-f]{64}',reg_sha) and re.fullmatch('[0-9a-f]{64}',projection_sha)
    assert sha((ROOT/'registration.lock.json').read_bytes())==reg_sha
    assert sha((ROOT/'archive_view.py').read_bytes())==projection_sha
    sys.path.insert(0,str(ROOT))
    import archive_view as views
    assigned=views.lane('query_a',reg_sha)
    assert len(assigned)==3 and {a[0] for a in assigned}==set(TASKS)
    expected=object_locators()
    for task,slot,ploc,tloc in assigned:
        assert slot=='Q1'
        for key,loc in [('prompt',ploc),('Q1',tloc)]:
            assert {k:loc[k] for k in expected[task][key]}==expected[task][key]
    gate=save(HERE/'lane_gate.lock.json',dict(registration_sha256=reg_sha,archive_view_sha256=projection_sha,lane_sha256=sha((HERE/'lane.py').read_bytes()),objects=expected))
    with ThreadPoolExecutor(3) as ex:
        rows=list(ex.map(lambda a:handle(views,a,expected),assigned))
    save(HERE/'manifest.json',dict(lane='query_a',rows=rows,registration_sha256=reg_sha,archive_view_sha256=projection_sha))
    files=['query_a/lane.py','query_a/lane_gate.lock.json','query_a/manifest.json']+[r[k] for r in rows for k in ('packet','source_proof')]
    h=save(HERE/'delivery.lock.json',dict(stage='frozen query projections',lane='query_a',registration_sha256=reg_sha,files={p:sha((ROOT/p).read_bytes()) for p in files}))
    print(h,[(r['task'],r['compact_bytes'],r['event_count'],r['clipped_payloads']) for r in rows])
if __name__=='__main__':
    import sys
    run(*sys.argv[1:])
