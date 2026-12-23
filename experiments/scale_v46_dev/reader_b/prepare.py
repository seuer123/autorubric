"""Project one fixed reader-B Q per task using the unchanged, bound v44 functions."""
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
V44 = ROOT.parent / 'scale_v44_dev/archive_view.py'
PROJECTION_SHA = '4570e5f5c1946601f2a5cd6eafed511561ef388eeb5b961732dca8428b232b6f'

def digest(b):
    return hashlib.sha256(b).hexdigest()

def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        assert data == path.read_bytes(), path
    else:
        with path.open('xb') as f:
            f.write(data)

def save(path, obj):
    store(path, (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)+'\n').encode())

def projection():
    assert digest(V44.read_bytes()) == PROJECTION_SHA
    s = importlib.util.spec_from_file_location('tac_archived_projection_v44', V44)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m

def collect(entry):
    task,slot,prompt_loc,query_loc=entry
    assert slot in ('Q1','Q2')
    a=projection()
    prompt,ps=a.source(prompt_loc,'prompt',task)
    events,qs=a.source(query_loc,'trace',task)
    packet=a.project(task,slot,prompt,events)
    compact=a.compact(packet)
    assert len(compact)<=56_000
    visible=packet['view']['events']
    ids=[a.address(e['id']) for e in events]
    assert ids==[e[0] for e in visible] and len(set(ids))==len(visible)
    native_calls={e['id'] for e in events if e.get('action') in a.ACTION_NAMES-a.NONTOOLS}
    pairs={a.address(e['id']):(a.address(e['cause']) if e.get('cause') in native_calls else None)
           for e in events if 'observation' in e}
    actual={i:v.get('for') for i,r,v in visible if r=='tool'}
    assert pairs==actual
    proof={'native_event_ids':ids,'receipt_to_origin':actual,'source':{'prompt':ps,'query':qs},
           'unpaired_tool_calls':[a.address(i) for i in sorted(native_calls) if a.address(i) not in pairs.values()],
           'unpaired_receipts':[i for i,v in pairs.items() if v is None],
           'finish_ids':[i for i,r,v in visible if r=='assistant' and v['kind']=='finish'],
           'task_prompt_readbacks':packet['protocol']['same_task_prompt_receipts'],
           'clipped_event_ids':[i for i,r,v in visible if v.get('partial') or v.get('omitted_bytes')]}
    p=HERE/'packets'/task/(slot+'.json')
    q=HERE/'proofs'/task/(slot+'.json')
    store(p,compact);save(q,proof)
    return {'task':task,'status':'ready','slot':slot,'source_role':slot,'packet':str(p.relative_to(ROOT)),
            'proof':str(q.relative_to(ROOT)),'source_git_blob':qs['blob'],'prompt_git_blob':ps['blob'],
            'source_sha256':qs['source_sha256'],'prompt_sha256':ps['source_sha256'],
            'packet_sha256':digest(compact),'objective_sha256':packet['normalized_prompt_sha256'],
            'visible_objective_sha256':digest(packet['objective'].encode()),'compact_bytes':len(compact),
            'clipped_payloads':len(proof['clipped_event_ids']),'native_receipts':len(actual),'event_count':len(ids),
            'explicit_finish':bool(proof['finish_ids'])}
