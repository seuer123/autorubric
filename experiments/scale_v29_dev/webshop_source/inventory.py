"""Check fixed public model archives in RAM; index only keys, env_index and opaque task-token hashes."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from hashlib import sha1,sha256
from pathlib import Path
import json
import re
import sys
from urllib.request import Request,urlopen

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]; sys.path.insert(0,str(EXP/'scale_v2_dev/source_expansion'))
from project_json import Document
H=lambda b:sha256(b).hexdigest()
P=json.loads((HERE/'protocol.json').read_bytes());STEP=P['checkpoint']
HOME=re.compile(r'\b(?:towels?|mugs?|sponges?|pillows?|curtains?|blankets?|napkins?|measuring cups?|shower mats?|bath mats?|desk mats?|tablecloths?)\b',re.I)
EXCLUDE=re.compile(r'\b(?:weapons?|guns?|rifles?|ammunition|explosive|knife|knives|tactical|firearm|chemical|insecticid\w*|pesticid\w*|poison\w*|acid|solvent|gas|tobacco|smoking|nicotine|alcohol|drug\w*|medical|health|therap\w*|pharma\w*|surg\w*|prescription|pill|automotive|airbag|engine|car|vehicle|motorcycle|security|lock|electronic|powered|heated|battery|electric|usb|adult|intimate|sex\w*|lingerie|baby|babies|toddler|kids?|child\w*|infants?|nursing|credit|finance|bank|payment|sanitary|menstrual|feminine|tampon|pregnan\w*|incontinence|veterinar\w*)\b',re.I)
def wire(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
def save(name,d):
    p=HERE/name;p.parent.mkdir(exist_ok=True,parents=True);b=wire(d)
    if p.exists():assert p.read_bytes()==b,p.name
    else:p.write_bytes(b)
    return H(b)
def fetch(u,cap,range_=None):
    head={'User-Agent':'offline-ordinary-webshop-reproducibility/1'}
    if range_:head['Range']=f'bytes={range_[0]}-{range_[1]-1}'
    with urlopen(Request(u,headers=head),timeout=65) as f:
        data=f.read(cap+1);assert len(data)<=cap
        return data,f.status,f.headers.get('Content-Range')
def repo_item(url):return json.loads(fetch(url,130000)[0])
def gitblob(b):return sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def rooturl(d):return 'https://huggingface.co/datasets/'+d['repository']+'/resolve/'+d['revision']+'/'
def paths():
    assert json.loads((HERE/'registration.lock.json').read_bytes())['files']['protocol.json']==H((HERE/'protocol.json').read_bytes())
    return P['roles'].items()

def projection(item):
    role,info=item
    url=rooturl(info);api='https://huggingface.co/api/datasets/'+info['repository']+'/tree/'+info['revision']
    root=repo_item(api);index=repo_item(api+'/'+STEP)
    lookup={o['path'].rsplit('/',1)[-1]:o for o in index}
    mbytes=fetch(url+'MANIFEST.sha256',120000)[0];assert gitblob(mbytes)==next(o['oid'] for o in root if o['path']=='MANIFEST.sha256')
    entries={}
    for l in mbytes.decode('ascii').splitlines():
        vals=l.split(maxsplit=1)
        if len(vals)==2:entries[vals[1].strip().lstrip('*').removeprefix('./')]=vals[0]
    prov_path=STEP+'/eval_provenance.txt';track_path=STEP+'/trajectories.jsonl'
    pb=fetch(url+prov_path,1024)[0];prov=dict(l.split('=',1) for l in pb.decode().splitlines() if '=' in l)
    assert gitblob(pb)==lookup['eval_provenance.txt']['oid']
    b,_,_=fetch(url+track_path+'?download=true',P['cap_bytes_per_archive'])
    so=lookup['trajectories.jsonl'];assert len(b)==so['size'] and H(b)==entries[track_path]
    if so.get('lfs'):assert so['lfs']['oid']==H(b)
    else:assert so['oid']==gitblob(b)
    schema=Counter();stepkeys=Counter();selected=[];rows=[];offset=0
    for line in b.splitlines(keepends=True):
        d=Document(line);fields=d.fields();schema[tuple(sorted(fields))]+=1; eid=d.scalar(fields['env_index']);assert isinstance(eid,int)
        a,z=fields['task'];goal=H(line[a:z]); steps=0
        for i,j in d.array(fields['steps']):
            sub=d.fields(i);stepkeys[tuple(sorted(sub))]+=1;steps+=1
        rows.append(dict(id=eid,goal_json_sha256=goal,line_sha256=H(line),offset=offset,length=len(line),steps_structural=steps));offset+=len(line)
        if role=='S1':
            # Only goal text, only in the Support namespace, and only for the pre-declared safe selection.
            if re.search(rb'towel|mug|sponge|pillow|curtain|blanket|napkin|measuring cup|shower mat|bath mat|desk mat|tablecloth',line[a:z],re.I):
                txt=d.scalar(fields['task']);m=HOME.search(txt)
                if m and not EXCLUDE.search(txt):selected.append((eid,m.group().lower()))
    assert len({r['id'] for r in rows})==len(rows)
    return role,dict(repo=info['repository'],revision=info['revision'],model_family=info['base_family'],policy=info['policy'],
                     source_url=url+track_path,path=track_path,sha256=H(b),archive_locator_git_oid=so['oid'],
                     manifest_sha256=H(mbytes),manifest_git_blob=gitblob(mbytes),manifest_model_file_sha256=entries[track_path],
                     bytes=len(b),eval_provenance=prov,eval_provenance_sha256=H(pb),eval_provenance_git_blob=gitblob(pb),
                     checkpoints=sorted(int(o['path'].split('_')[-1]) for o in root if o['type']=='directory' and o['path'].startswith('global_step_')),
                     top_schema=[{'keys':list(k),'rows':v} for k,v in sorted(schema.items())],step_schema=[{'keys':list(k),'occurrences':v} for k,v in sorted(stepkeys.items())],
                     archive_rows=rows),selected

def main():
    with ThreadPoolExecutor(4) as pool:results=list(pool.map(projection,paths()))
    by={role:data for role,data,_ in results};lookup={s:{r['id']:r for r in d['archive_rows']} for s,d in by.items()}
    allids=sorted(set.intersection(*(set(v) for v in lookup.values())))
    good=[i for i in allids if len({v[i]['goal_json_sha256'] for v in lookup.values()})==1]
    s1_terms=next(tags for role,_,tags in results if role=='S1')
    goal_counts=Counter(lookup['S1'][i]['goal_json_sha256'] for i in good)
    ordinary=sorted((i,category) for i,category in s1_terms if i in good and goal_counts[lookup['S1'][i]['goal_json_sha256']]==1)
    h=save('source_index.json',{'archives':by})
    pair={a+'|'+b:sum(lookup[a][i]['goal_json_sha256']==lookup[b][i]['goal_json_sha256'] for i in set(lookup[a])&set(lookup[b])) for a in lookup for b in lookup if a<b}
    hash_overlap=set.intersection(*({r['goal_json_sha256'] for r in v.values()} for v in lookup.values()))
    print('role counts, shared-id, raw-goal-equal, household-terms on S1, common any-position, pairwise', {s:len(d) for s,d in lookup.items()},len(allids),len(good),len(s1_terms),len(hash_overlap),pair,flush=True)
    key_counts={s:v['step_schema'] for s,v in by.items()}
    save('intersection.json',{'exact_id_intersection':len(allids),'exact_id_and_goal_intersection':len(good),'any_position_goal_intersection':len(hash_overlap),'paired_id_goal_counts':pair,'s1_household_terms':len(s1_terms),'common_id_range':[min(allids),max(allids)] if allids else None,'role_counts':{s:len(v) for s,v in lookup.items()},'steps':key_counts,'registered_pilot_candidate_count':len(ordinary)})
    if not ordinary:
        print('No qualifying household pilot under the initial representation, no Query opened.',flush=True)
        return
    first,cat=ordinary[0]
    spec=dict(scope='One prelocked ordinary household development witness only, no archived scores or hidden targets; all other Query contents unopened.',
              role_registration_sha256=H((HERE/'registration.lock.json').read_bytes()),source_index_sha256=h,env_index=first,
              matched_term=cat,goal_json_sha256=lookup['S1'][first]['goal_json_sha256'],roles={s:{**lookup[s][first],'archive_sha256':by[s]['sha256']} for s in lookup})
    pilot=save('pilot.lock.json',spec)
    diversity=Counter(len(set(by[s]['model_family'] for s in ('S1','S2','S3'))) for i in good)
    summary=dict(shared_ids=allids,identical_goal_ids=good,goals_unique_within_intersection=len({lookup['S1'][i]['goal_json_sha256'] for i in good}),
                 retained_archived_roles_per_task=4,support_policy_count=3,support_foundation_family_count=1,query_family='Olmo3-7B',
                 numeric_id_range=[min(allids),max(allids)],source_bytes=sum(v['bytes'] for v in by.values()),
                 role_counts={s:len(v) for s,v in lookup.items()},pilot_id=first,pilot_lock_sha256=pilot,
                 source_body_policy='Whole files hashed as opaque in memory; decoded fields for unselected Q are integer env_index and field names only. No rewards/results/expected targets or step values were decoded.')
    save('inventory.json',summary)
    print('index',len(allids),len(good),'pilot',first,cat,'pilot-lock',pilot,'source bytes',summary['source_bytes'])
    print('schema',{s:v['step_schema'] for s,v in by.items()})
if __name__=='__main__':main()
