"""Metadata and one predeclared retail scenario description. Never select user instructions, outcomes or build steps."""
from urllib.request import urlopen, Request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import base64
import hashlib
import json
import re
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
sys.path.insert(0,str(EXP/'scale_v27_dev/appworld_scope'))
from explorer import field_offsets, endvalue, space

REG=json.loads((HERE/'registration.lock.json').read_bytes())
C=REG['release_commit']
REPO='sierra-research/hyper-tau-bench'
API='https://api.github.com/repos/'+REPO+'/'
RAW='https://raw.githubusercontent.com/'+REPO+'/'+C+'/'
D=lambda b:hashlib.sha256(b).hexdigest()


def download(url,limit):
    for _ in range(2):
        try:
            with urlopen(Request(url,headers={'User-Agent':'paper-source-catalog-only','Accept':'application/vnd.github+json'}),timeout=12) as resp:
                data=resp.read(limit+1)
            assert len(data)<=limit
            return data
        except OSError as last:
            err=last
    raise err


def source(path):
    try:
        return download(RAW+path,1000000)
    except OSError:
        d=json.loads(download(API+'contents/'+path+'?ref='+C,1200000))
        assert d['encoding']=='base64'
        return base64.b64decode(d['content'])


def objs(data,begin=0):
    a=space(data,begin);assert data[a]==91
    i=space(data,a+1)
    while data[i]!=93:
        row,e=field_offsets(data,i);yield row
        i=space(data,e)
        if data[i]==44:i=space(data,i+1)


def val(b,span):
    a,c=span
    return json.loads(b[a:c])


def run():
    assert D((HERE/'registration.lock.json').read_bytes())=='cba639c4017133f64615f9a726b7383eedd2c4a83718a16d62e668f63b2f4240'
    for p,h in REG['prior_bindings'].items():assert D((EXP/p).read_bytes())==h
    paths=['web/leaderboard/public/build-trajectories/manifest.json','web/leaderboard/public/build-trajectories/rel007.json','web/leaderboard/public/hyper-submissions/manifest.json','data/tau2/domains/retail_plus/new_tasks_source.json','data/tau2/domains/retail_plus/policy.md','README.md','web/leaderboard/README.md']
    with ThreadPoolExecutor(max_workers=10) as pool:
        jobs={p:pool.submit(source,p) for p in paths}
        trees=pool.submit(download,API+'git/trees/'+C+'?recursive=1',7000000)
        releases=pool.submit(download,API+'releases?per_page=20',100000)
        data={p:f.result() for p,f in jobs.items()}
        tree=json.loads(trees.result()); rr=json.loads(releases.result())
    assert not tree['truncated']
    blobs=[itm for itm in tree['tree'] if itm['type']=='blob']
    by={itm['path']:itm for itm in blobs}
    for p,b in data.items():assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()==by[p]['sha']
    b=data[paths[3]]
    ids=[];selected=None
    for row in objs(b):
        ident=val(b,row['id']);ids.append(ident)
        if ident==REG['chosen_only']:
            desc=val(b,row['description'])
            flat=json.dumps(desc,ensure_ascii=False).lower()
            terms={k:bool(re.search(r'\b'+k+r'\b',flat)) for k in ['exchange','return','cancel','delivery','status','refund','membership','warranty','item','price','replacement','delivered','discount','shipping','damaged','payment','purchase']}
            selected={'id':ident,'source_description_sha256':D(b[slice(*row['description'])]),
                      'coarse_description_terms_present':[k for k,v in terms.items() if v],
                      'description_fields':sorted(desc) if isinstance(desc,dict) else [],
                      'source_top_level_fields':sorted(row),'actual_eval_criteria_read':False,'user_details_read':False}
    assert ids==list(map(str,range(114,124))) and selected
    b=data[paths[0]];fs,_=field_offsets(b,0);meta=[]
    for obj in objs(b,fs['tasks'][0]):
        domain=val(b,obj['domain'])
        if domain=='retail_plus':
            meta.append({k:val(b,obj[k]) for k in ['task_id','file','builder','slot']})
    sample=data[paths[1]];outer,_=field_offsets(sample,0)
    structures={}
    for k,(a,e) in outer.items():
        if k in ('steps','events','build','trajectory','run','meta','metadata','evaluations','items','result','eval_tasks'):
            first=space(sample,a)
            if sample[first]==123:
                f,_=field_offsets(sample,first);structures[k]=sorted(f)
            elif sample[first]==91:
                first=space(sample,first+1)
                if sample[first]==123:
                    f,_=field_offsets(sample,first);structures[k]=sorted(f)
    # Values of task IDs are never printed or retained. Determine if eval_tasks holds native records.
    a,z=outer['eval_tasks'];i=space(sample,a+1); kind={};declared_ids=0;max_chars=0
    while sample[i]!=93:
        j=endvalue(sample,i); lead=sample[i:i+1].decode()
        kind[lead]=kind.get(lead,0)+1
        if lead=='"':
            ident=sample[i:j]; max_chars=max(max_chars,len(ident)-2)
            declared_ids+=int(bool(re.fullmatch(rb'"[0-9A-Za-z_-]{1,48}"',ident)))
        i=space(sample,j)
        if sample[i]==44:i=space(sample,i+1)
    shape_counts={}
    for ob in objs(sample,outer['items'][0]):
        def enum(name):
            if name not in ob:return None
            raw=sample[slice(*ob[name])]
            return val(sample,ob[name]) if re.fullmatch(rb'"[a-zA-Z_ -]{1,35}"',raw) else 'other'
        signature=(enum('k'),enum('phase'),tuple(sorted(ob)))
        shape_counts[signature]=shape_counts.get(signature,0)+1
    eval_item_shapes=[{'kind':key[0],'phase':key[1],'keys':list(key[2]),'count':value} for key,value in shape_counts.items()]
    subs=json.loads(data[paths[2]])['submissions']
    released=[x['path'] for x in blobs if x['path'].startswith('web/leaderboard/public/build-trajectories/')]
    source_links={p:{'url':RAW+p,'sha256':D(b),'bytes':len(b),'git_blob':by[p]['sha']} for p,b in data.items()}
    doc=data['README.md'].decode().splitlines()
    web=data['web/leaderboard/README.md'].decode().splitlines()
    results={'task_catalog':{'author_marked_new_ids':ids,'do_not_open_old_protected_numeric_aliases':['114'],'uninspected_ids':[i for i in ids if i!=REG['chosen_only']],'predeclared_witness':selected},
             'structure':{'immutable_repo_tree_entries':len(tree['tree']),'complete_official_tree':True,'pinned_release_assets_named':sum(len(s['assets']) for s in rr),'release_page_entries_checked':len(rr),'outer_retail_slots':meta,'builder_manifest_entries':len(subs),'build_directory_files':len(released),'build_files':sum(bool(re.search(r'/rel\d+\.json$',k)) for k in released),'kit_files':sum(k.endswith('.kit.json') for k in released),'outer_rel007_public_schema':sorted(outer),'eval_tasks_value_types':kind,'eval_task_ids_matching_short_identifier':declared_ids,'longest_eval_task_string_length':max_chars,'outer_item_shapes':eval_item_shapes,'first_declared_container_field_names':structures,'published_blobs_under_documented_inner_run_dir':sum(k.startswith('data/simulations/hyper_tau/') for k in by),'doc_locations':{'local_full_event_stream':[i+1 for i,l in enumerate(doc) if 'full event stream' in l],'build_only_web_export':[i+1 for i,l in enumerate(web) if 'Scrubbed build trajectories' in l]}},
             'new_inner_customer_service_episodes_verified':0,'new_tasks_with_3_support_plus_independent_query_verified':0,'new_family_denominator':None,'new_formal_admissions':0,'body_exposure':'One preregistered author description only. On the one distinct outer retail builder sample only the structural field names are read. No heldout/other scenario instructions, outcome values, code contents, model dialogue or personal information is retained.','sources':source_links}
    out=(json.dumps(results,indent=2)+'\n').encode()
    p=HERE/'evidence.json'
    if p.exists():assert p.read_bytes()==out
    else:p.write_bytes(out)
    print('chosen',selected,'outer schema',sorted(outer),'containers',structures,'retail slots',len(meta),'source files',len(released))


if __name__=='__main__':
    run()
