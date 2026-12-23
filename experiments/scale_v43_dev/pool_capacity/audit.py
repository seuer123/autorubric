"""Compute distinct provider and distinct blob capacity using only nonrecursive Git directory objects."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1,sha256
from pathlib import Path
import argparse,gzip,json,re,time
from urllib.error import HTTPError
from urllib.request import urlopen,Request

HERE=Path(__file__).resolve().parent
V43=HERE.parent;V42=V43.parent/'scale_v42_dev'/'source_feasibility'
PRIOR='a070b41ce5e0fe1615911b3c1c4d57e816491b6fff380e899c3284e0e561fe60';REG='cb1b0bb6c1a8eb61e2ea8b44e459aa1ceacf78ebafc80c0a536efd01db94a3b4'
EXP='experiments';ORG='TheAgentCompany';REV='f9b1e9411fcb554e76509a0e1bc8fe7f8b0e69d6';PREF='20241217_OpenHands-0.14.2-'
FAMILIES={'gemini-1.5-pro':'Google','gemini-2.0-flash':'Google','gpt-4o-2024-08-06':'OpenAI','llama-3.1-405b':'Meta','llama-3.1-70b':'Meta','llama-3.3-70b':'Meta','nova-pro-v1:0':'Amazon','qwen2-72b':'Qwen/Alibaba','qwen2.5-72b':'Qwen/Alibaba','sonnet-20241022':'Anthropic'}

def h(b): return sha256(b).hexdigest()
def encode(x): return (json.dumps(x,sort_keys=True,indent=2)+'\n').encode()
def store(p,b):
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
def treehash(rows):
    b=b''.join(r['mode'].lstrip('0').encode()+b' '+r['path'].encode()+b'\0'+bytes.fromhex(r['sha']) for r in sorted(rows,key=lambda e:(e['path']+('/' if e['type']=='tree' else '')).encode()));return sha1(b'tree '+str(len(b)).encode()+b'\0'+b).hexdigest()
def child(t,name):return next(e['sha'] for e in t if e['path']==name and e['type']=='tree')
def inputs():
    raw=(V42/'delivery.lock.json').read_bytes();assert h(raw)==PRIOR
    prior=json.loads(raw)['files']; b=(V42/'tree_metadata.json.gz').read_bytes();assert h(b)==prior['tree_metadata.json.gz']
    source=json.loads(gzip.decompress(b));tabs={(t['repo'],t['oid']):t['children'] for t in source['trees']};assert all(treehash(rs)==oid for (_,oid),rs in tabs.items())
    r=(V43/'registration.lock.json').read_bytes();assert h(r)==REG
    dlock=(V43/'design.lock.json').read_bytes();assert h(dlock)==json.loads(r)['files']['design.lock.json'];des=(V43/'design.json').read_bytes();design_lock=json.loads(dlock)
    if 'files' in design_lock:assert h(des)==design_lock['files']['design.json']
    else:assert h(des) in design_lock.values()
    reg=json.loads(des);protected=set(reg['protected_office_title_keys']);assert len(protected)==41
    assert source['commits'][EXP]['revision']==REV
    def descend(repo,*nodes):
        oid=source['commits'][repo]['root_git_tree']
        for n in nodes:oid=child(tabs[repo,oid],n)
        return tabs[repo,oid]
    tasks={r['path'] for r in descend('TheAgentCompany','workspaces','tasks') if r['type']=='tree'};assert len(tasks)==175 and 'example' in tasks
    releases={r['path'][len(PREF):]:r['sha'] for r in descend(EXP,'evaluation','1.0.0') if r['type']=='tree' and r['path'].startswith(PREF)};assert releases.keys()==FAMILIES.keys()
    # A shared prior inventory reconstructs paths locally. New output never stores task titles in clear text.
    names={s['path'] for t in tabs.values() for s in t}|{f'traj_{task}-image.json.gz' for task in tasks}
    return tabs,tasks,protected,releases,{h(s.encode()):s for s in names}

def gettree(oid):
    url=f'https://api.github.com/repos/{ORG}/{EXP}/git/trees/{oid}'
    for i in range(2):
        try:
            with urlopen(Request(url,headers={'User-Agent':'metadata-only-submission-inventory'}),timeout=15) as r:v=json.loads(r.read());break
        except HTTPError as ex:
            if i or ex.code not in (429,500,502,503):raise
            time.sleep(.8)
    assert v['sha']==oid and not v['truncated'] and treehash(v['tree'])==oid
    return [{k:e[k] for k in ('mode','type','sha','path','size') if k in e} for e in v['tree']]

def acquire():
    tabs,tasks,prot,releases,names=inputs()
    def retrieve(oid):return tabs[(EXP,oid)] if (EXP,oid) in tabs else gettree(oid)
    def model(m):
        parent=releases[m];root=retrieve(parent);tid=child(root,'trajectories');roles=retrieve(tid);return [(parent,root),(tid,roles)]
    trees={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for segment in pool.map(model,sorted(releases)):
            for oid,rs in segment:
                out=[]
                for row in rs:
                    p=row['path'];digest=h(p.encode());assert digest in names,('unrecognized_name_metadata_only',digest)
                    out.append({**{k:v for k,v in row.items() if k!='path'},'name_digest':digest})
                trees[oid]=out
    return {'registration_sha256':REG,'prior_lock_sha256':PRIOR,'repo':ORG+'/'+EXP,'revision':REV,'trees':trees}

def summarize(pack):
    _,tasks,protected,releases,names=inputs();tables={oid:[{**r,'path':names[r['name_digest']]} for r in rs] for oid,rs in pack['trees'].items()}
    assert all(treehash(rs)==oid for oid,rs in tables.items()) and set(protected)<=tasks
    bytask={t:{} for t in tasks};ms={}
    for model,root in sorted(releases.items()):
        oid=child(tables[root],'trajectories');entries=tables[oid]
        seen=set()
        for r in entries:
            path=r['path'];m=re.fullmatch('traj_(.+)-image\\.json\\.gz',path)
            if r['type']=='blob' and m and r.get('size',0)>0 and m[1] in tasks:
                t=m[1];assert t not in seen;seen.add(t);bytask[t][model]=r['sha']
        ms[model]={'developer_group':FAMILIES[model],'submission_tree':root,'trajectory_tree':oid,'protected41':len(seen&protected),'nonexample174':len(seen-{'example'}),'task_including_example':len(seen)}
    rows=[]
    for t,records in sorted(bytask.items()):
        if t=='example':continue
        groups={}
        for m,blob in records.items():groups.setdefault(FAMILIES[m],set()).add(blob)
        # Maximum bipartite matching: each group must supply one unique nonempty blob.
        match={}
        def assign(group,used):
            for blob in sorted(groups[group]):
                if blob in used:continue
                used.add(blob)
                if blob not in match or assign(match[blob],used):match[blob]=group;return True
            return False
        max_prov=sum(assign(g,set()) for g in sorted(groups))
        rows.append({'opaque_task_sha256':h(t.encode()),'protected_office':t in protected,'model_histories':len(records),'distinct_history_blob_ids':len(set(records.values())),'present_developer_groups':len(groups),'max_distinct_group_and_blob_roles':max_prov})
    def cohort(rs):
        return {'denominator':len(rs),'histogram_model_submissions':dict(Counter(r['model_histories'] for r in rs)),'histogram_distinct_blobs':dict(Counter(r['distinct_history_blob_ids'] for r in rs)), 'histogram_distinct_group_and_blob':dict(Counter(r['max_distinct_group_and_blob_roles'] for r in rs)), 'at_least_five_distinct_developers_and_blobs':sum(r['max_distinct_group_and_blob_roles']>=5 for r in rs),'at_least_six_distinct_developers_and_blobs':sum(r['max_distinct_group_and_blob_roles']>=6 for r in rs)}
    return {'registration_sha256':REG,'source_commit':REV,'submission_prefix':PREF,'provider_basis':'named model developer series; not hosting accounts, seeds, or proof of semantic independence','number_named_model_submissions':len(ms),'model_developer_groups':len(set(FAMILIES.values())),'models':ms,'protected_office41':cohort([r for r in rows if r['protected_office']]),'all_nonexample174':cohort(rows),'scope':{'task_bodies_read':0,'trajectory_bodies_read':0,'evaluation_result_bodies_or_directory_contents_fetched':0,'new_roles_or_tasks_enrolled':0},'task_rows':sorted(rows,key=lambda r:r['opaque_task_sha256'])}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--fetch',action='store_true');x=a.parse_args();p=HERE/'git_tree_metadata.json.gz'
    if x.fetch:store(p,gzip.compress(encode(acquire()),mtime=0))
    d=summarize(json.loads(gzip.decompress(p.read_bytes())));store(HERE/'capacity.json',encode(d));print(d['protected_office41'],d['all_nonexample174'])
