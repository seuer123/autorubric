"""Replay only Support selection; no Query, grader, score or generated criterion is opened."""
from collections import Counter,defaultdict
from hashlib import sha256
from itertools import combinations,product
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
V26=HERE.parent
V25=V26.parent/'scale_v25_dev'
SOURCE=V25/'bfcl_study'
sys.path.insert(0,str(SOURCE))
from select_support import canonical,freeze_order,pair_scores,rank_features
BASE=V25/'bfcl_batch/v2'
OVER=V26/'bfcl_projection'
POOL=V26/'bfcl_pool'
STUDY=V26/'bfcl_study'
def read(path):return json.loads(path.read_bytes())
def digest(path):return sha256(path.read_bytes()).hexdigest()
def save(path,data):
    raw=(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    if path.exists():assert path.read_bytes()==raw,path
    else:path.write_bytes(raw)
def load_track(task,r):
    rel=f'support/{task}/{r}.json'
    root=POOL if r in ('S4','S5','S6','S7') else OVER
    lock=read(root/'material.lock.json')['files']
    if rel not in lock:
        assert root==OVER
        root=BASE;lock=read(root/'material.lock.json')['files']
    f=root/rel;assert lock[rel]==digest(f)
    privacy=OVER/'privacy_addendum/results.json'
    if privacy.is_file() and root==OVER:
        for item in read(privacy)['source_rows']:
            if item.get('source_group')=='original' and item['file']==rel:
                assert item['base_sha256']==lock[rel]
                f=OVER/item['replacement_file'];assert digest(f)==item['replacement_sha256']
    obj=read(f);assert obj['role']==r and obj['task']==task
    return obj['events']
def rank(task,group):
    feats={s:rank_features(v) for s,v in group.items()}
    seed=read(SOURCE/'protocol.json')['first_comparison']['seed']
    choices=[]
    for a,b in combinations(sorted(group),2):
        cov,con=pair_scores(feats[a],feats[b])
        choices.append(dict(pair=[a,b],coverage=list(cov),contrast=con,tie=freeze_order(seed,task+':'+a+','+b)))
    criteria={'random':lambda r:r['tie'],'coverage':lambda r:(r['coverage'],r['tie']),
              'evidence':lambda r:(r['contrast']['receipt_opposition'],r['contrast']['same_args_different_receipt'],r['contrast']['different_args_and_receipt'],r['coverage'],r['tie'])}
    return choices,{name:max(choices,key=fn) for name,fn in criteria.items()}
def observations(track):
    turn=0;calls={};out=defaultdict(list)
    for e in track:
        if e['kind']=='user':turn+=1
        elif e['kind']=='call':calls[e['id']]=e
        elif e['kind']=='tool':
            call=calls[e['call_id']]
            out[turn,e['operation']].append((call,e))
    return out
def all_data():
    for row in read(POOL/'admission.json')['rows']:
        t=row['task'];roles=['S1','S2','S3']+row['eligible_slots']
        tracks={r:load_track(t,r) for r in roles}
        yield t,tracks
def witnesses(pair,obs):
    a,b=(obs[s] for s in pair)
    for key in sorted(set(a)&set(b)):
        for (ca,ea),(cb,eb) in product(a[key],b[key]):
            if canonical(ea['result'])!=canonical(eb['result']):
                yield key,ca,ea,cb,eb,len(a[key]),len(b[key])
def compact(x):
    if isinstance(x,dict):return {k:compact(v) for k,v in x.items() if len(k)<27 and '[private-' not in k}
    if isinstance(x,list):return '['+','.join(str(compact(a)) for a in x[:1])+']'
    if isinstance(x,str):
        if x.startswith('[private-'):return 'opaque'
        return '<string>'
    return type(x).__name__
if __name__=='__main__':
    ct=Counter();same=defaultdict(set)
    for task,tracks in all_data():
        _,r=rank(task,tracks);allobs={k:observations(v) for k,v in tracks.items()}
        for (turn,op),c1,e1,c2,e2,n,m in witnesses(r['evidence']['pair'],allobs):
            if c1['args']==c2['args']:
                ct[op]+=1;same[op].add((str(compact(e1['result'])),str(compact(e2['result']))))
    for k,n in ct.most_common():print(k,n,list(same[k])[:2])
