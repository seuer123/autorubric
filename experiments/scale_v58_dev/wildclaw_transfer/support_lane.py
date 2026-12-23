"""Open only the pre-enrolled WildClaw Support traces. No Query, goals, or score fields."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
from urllib.error import HTTPError,URLError

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]; REPO=EXP.parent
V56=EXP/'scale_v56_dev'/'wildclaw_projection'
V57=EXP/'scale_v57_dev'/'compound_readback'
V56LOCK='b4fe7631394afc815b58f33a4e611bf0dac05d1da64dcc6cf995dfdc559522c4'
V57LOCK='edcf25d2b5e1d2ee5d304631d0b297f5fccbf64a8e395345640908216c20ac83'
REG='fe5373aceb731e6a8632194b0ee0a6512c5f724779139898eb9b16a403b9dcf8'
REV='f2cafb4e53d0f5ae8edd2097c3b60276ecf2d04f'
SLOTS=['S1','S2','S3','S4']
CLOCK=re.compile(r'^\[(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{4}-\d\d-\d\d \d\d:\d\d UTC\] ')
GT=re.compile(r'(?<![\w.-])(?:\./)?gt/')

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def digest(b):return sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def bound(path,h):
    b=path.read_bytes()
    if digest(b)!=h:raise ValueError('file digest mismatch: '+str(path))
    return b
def store(path,obj):
    data=canonical(obj)+b'\n'
    if path.exists():
        if path.read_bytes()!=data:raise ValueError(f'prior artifact differs: {path.name}')
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:f.write(data)
    return digest(data)
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod
def prereg():
    v56=json.loads(bound(V56/'delivery.lock.json',V56LOCK));bound(V57/'delivery.lock.json',V57LOCK)
    for n in ['next_transfer_reservation.json','projector.py','protocol.json']:
        bound(V56/n,v56['files'][n])
    reg=json.loads(bound(V56/'next_transfer_reservation.json',REG))
    assert reg['source_revisions']['traces']==REV and reg['development_mechanism_lock_sha256']==V57LOCK
    selected=[(row['task'],slot,row['roles'][slot]) for row in reg['roles'] for slot in SLOTS]
    assert len(selected)==20 and len({r['source_git_blob'] for _,_,r in selected})==20
    for task,slot,r in selected:
        assert re.fullmatch(r'[A-Za-z0-9_]+',task)
        assert r['rfilename']==f"traces/{r['model']}/{task}.jsonl" and r['source_bytes']>0
    return selected

def link_audit(events):
    calls=defaultdict(list);returns=defaultdict(list)
    for e in events:
        for c in e['calls']:calls[c['id']].append((e,c))
        if e['role']=='toolResult':returns[e['link']].append(e)
    valid=[]
    for k,group in calls.items():
        ret=returns.get(k,[])
        if k and len(group)==len(ret)==1:
            e,c=group[0];r=ret[0]
            if e['pos']<r['pos'] and c['name']==r['tool']:valid.append([e['pos'],r['pos'],e['id'],r['id'],c['name']])
    n=sum(map(len,calls.values()));m=sum(map(len,returns.values()))
    return {'native_calls':n,'native_receipts':m,'unique_ordered_matched':len(valid),'unmatched_calls':n-len(valid),
            'unmatched_receipts':m-len(valid),'binding_sha256':digest(canonical(valid))}

def one(item,shared):
    task,slot,src=item
    row={'task':task,'slot':slot,'source_git_blob':src['source_git_blob'],'source_bytes':src['source_bytes'],'model':src['model'],'provider':src['provider'],
         'source_path':src['rfilename']}
    try:
        for attempts in (1,2):
            try:
                record=shared.fetch(task,src)
                break
            except (HTTPError,URLError,TimeoutError) as exc:
                if attempts==2 or isinstance(exc,HTTPError) and exc.code<500 and exc.code!=429:raise
        events=record['events']
        assert record['git_blob']==src['source_git_blob'] and record['source_bytes']==src['source_bytes']
        risky=[e['pos'] for e in events if any(GT.search(canonical(c['arguments']).decode()) for c in e['calls'])]
        users=[e['text'] for e in events if e['role']=='user'];trimmed=[CLOCK.sub('',s,count=1) for s in users]
        prox=shared.projected_role(record,'support');n=len(canonical(prox));assert n<=60000
        p=HERE/'support'/'packets'/task/(slot+'.json')
        row.update({'status':'ok','raw_sha256':record['source_sha256'],'network_gets':attempts,'source_normalized_public_sha256':digest(canonical(events)),
                    'raw_user_sha256':[digest(x.encode()) for x in users],'clock_normalized_user_sha256':[digest(x.encode()) for x in trimmed],
                    'clock_normalized_user_block_sha256':[digest(canonical([{'type':'text','text':x}])) for x in trimmed],
                    'recognized_clock_prefix':[bool(CLOCK.match(u)) for u in users],'all_user_visible_task_text_sha256':digest(canonical(trimmed)),
                    'source_links':link_audit(events),'capped_links':link_audit(prox['events']),'projection':prox['stats'],
                    'compact_bytes':n,'omitted_event_ranges':prox['omitted_event_ranges'],'visible_parser':'exact registered shared.fetch; no separate synthetic-message filter',
                    'score_header_records_parsed':0,'potential_expected_directory_call_positions':risky,
                    'last_public_role':events[-1]['role'] if events else None,'last_public_id':events[-1]['id'] if events else None,
                    **shared.user_binding(events),'packet':str(p.relative_to(HERE/'support')),'packet_sha256':store(p,prox)})
        return row,prox
    except Exception as e:
        row.update({'status':'technical_failure','error_type':type(e).__name__,'reason':str(e)[:380]})
        return row,None

def verify_own_lock():
    p=HERE/'support'/'delivery.lock.json';j=load(p)
    for n,h in j['files'].items():bound(HERE/'support'/n,h)
    manifest=load(HERE/'support'/'manifest.json')
    assert len(manifest['rows'])==20 and len({(r['task'],r['slot']) for r in manifest['rows']})==20
    return j

def main():
    import shared
    import route
    p=argparse.ArgumentParser()
    p.add_argument('--registration-sha256',required=True)
    p.add_argument('--verify',action='store_true')
    args=p.parse_args()
    regfile=HERE/'registration.lock.json'
    bound(regfile,args.registration_sha256)
    registered=shared.registry();items=prereg()
    assert len(registered)==5 and hash_order(registered)==hash_order(load(V56/'next_transfer_reservation.json')['roles'])
    dest=HERE/'support'
    if args.verify or (dest/'delivery.lock.json').exists():
        seal=verify_own_lock()
        assert seal['registration_sha256']==args.registration_sha256
        print('Verified 20 registered Support placements and all released packet hashes.')
        return
    with ThreadPoolExecutor(max_workers=6) as pool:
        outputs=list(pool.map(lambda i:one(i,shared),items))
    rows=[x[0] for x in outputs]
    collection=defaultdict(dict)
    for ((task,slot,_),(_,view)) in zip(items,outputs):
        if view is not None:
            collection[task][slot]=view
    resolved=[]
    for task in dict.fromkeys(r['task'] for r in rows):
        task_rows=[r for r in rows if r['task']==task]
        if set(collection[task])!=set(SLOTS):
            resolved.append({'task':task,'status':'incomplete','all_pairs':[],'unavailable_slots':[r['slot'] for r in task_rows if r['status']!='ok']})
            continue
        route_row=route.choose(task,collection[task])
        assert len(route_row['all_pairs'])==6
        normalized=[r['normalized_user_sha256'] for r in task_rows]
        corresponding=all(normalized[0]==s for s in normalized[1:]) and bool(normalized[0])
        route_row.update({'status':'complete','four_support_user_sequences_equal_after_clock':corresponding,
                          'capped_pair_signatures':[r['capped_links']['binding_sha256'] for r in task_rows],
                          'possible_expected_directory_mentions':any(r['potential_expected_directory_call_positions'] for r in task_rows)})
        for r in task_rows:
            assert route_row['matched_call_receipts'][r['slot']]==r['capped_links']['unique_ordered_matched']
        resolved.append(route_row)
    manifest={'registration_sha256':args.registration_sha256,'reservation_sha256':REG,'rows':rows}
    selection={'registration_sha256':args.registration_sha256,'rows':resolved}
    files={'manifest.json':store(dest/'manifest.json',manifest),'selection.json':store(dest/'selection.json',selection)}
    for r in rows:
        if r['status']=='ok':files[r['packet']]=r['packet_sha256']
    lock=store(dest/'delivery.lock.json',{'registration_sha256':args.registration_sha256,
         'support_lane_sha256':digest(Path(__file__).read_bytes()),'local_files_root':'support/','files':files})
    verify_own_lock()
    print('ready',sum(r['status']=='ok' for r in rows),'of 20,',sum(len(r['all_pairs']) for r in resolved),'comparisons, lock',lock)
def hash_order(roles):
    return digest(canonical([(r['task'],{s:r['roles'][s] for s in SLOTS}) for r in roles]))
if __name__=='__main__':main()
