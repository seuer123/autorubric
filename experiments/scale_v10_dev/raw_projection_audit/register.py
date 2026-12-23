"""Register existing source roles, quarantine every Query trial across both models, then seal candidate coordinates."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,json,re,sys
OUT=Path(__file__).resolve().parent
EXP=OUT.parents[1]
REPO=EXP.parent
FORMAL=EXP/'formal_v1/tool/materials'
REF=FORMAL.parent/'reference/study'
COHORT=EXP/'scale_v3_dev/next_cohort'
PRIOR=EXP/'scale_v9_dev/pool_capacity/expanded'
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/tau-dec-cache')
SOURCE=EXP/'scale_v1/tool/source_manifest.json'
MODELS=('gpt-4o','sonnet-35-new')
COMMIT='59a200c6d575d595120f1cb70fea53cef0632f6b'
HEAD=re.compile(rb'(?m)^  \{\n    "task_id": (\d+),')
TRIAL=re.compile(rb'(?m)^    "trial": (\d+)(?:,)?$')
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def h(p):return sha(p.read_bytes())
def write(p,obj,create):
    b=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    if create and not p.exists():
        p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    if p.read_bytes()!=b:raise ValueError('Changed output '+str(p))

def checked(base,name):
    lock=read(base/'materials.lock.json')['files']
    assert h(base/name)==lock[name]
    return read(base/name)

def object_at(raw,markers,i):
    st=markers[i].start()+2;stop=markers[i+1].start() if i+1<len(markers) else len(raw)
    return raw[st:raw.rindex(b'\n  }',st,stop)+4]

def register(create=False,cache=CACHE):
    tasks=checked(FORMAL,'role_index.json')['tasks']
    roles=checked(FORMAL,'source_roles.json')['rows']
    old=checked(COHORT,'candidate_runs.json');old_tasks={r['task'] for r in old}
    oldlock=read(PRIOR/'materials.lock.json')['files']
    for n in ('support_provenance.json',):assert h(PRIOR/n)==oldlock[n]
    old_exp=read(PRIOR/'support_provenance.json')['new_supports']
    assert len(old_tasks)==18 and len(old)==216 and len(old_exp)==35
    targets={r['source_task']:r for r in tasks};aliases={r['task_alias']:r['source_task'] for r in tasks}
    assert len(targets)==47 and len(roles)==470 and not set(targets)&old_tasks
    scenes={r['source_scenario_opaque_sha256'] for r in tasks}
    assert len(scenes)==47 and not scenes&{r['scenario_sha256'] for r in old}
    manifest=read(SOURCE);models={}
    for m in manifest:
        name=Path(m['path']).name;model,domain=name[:-5].rsplit('-',1)
        assert model in MODELS and domain in ('retail','airline') and m['commit_sha']==COMMIT and m['git_blob_verified']
        models[m['sha256']]=(name,model,domain)
    fixed={(r['source_file_sha256'],r['archive_index']):r for r in roles}
    assert len(fixed)==len({r['source_record_sha256'] for r in roles})==len({r['visible_source_sha256'] for r in roles})==470
    assert not {r['visible_source_sha256'] for r in roles}&{r['visible_sha256'] for r in old}
    units=defaultdict(list);archives=[];seen=set()
    for m in manifest:
        name,model,domain=models[m['sha256']];b=(cache/name).read_bytes()
        assert sha(b)==m['sha256'] and len(b)==m['bytes']
        assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==m['git_blob_sha']
        marks=list(HEAD.finditer(b));assert len(marks)==len(re.findall(rb'(?m)^  \{\n',b))
        for i,mk in enumerate(marks):
            t='tau-'+domain+'-'+mk[1].decode()
            if t not in targets:continue
            obj=object_at(b,marks,i);trial=TRIAL.findall(obj);assert len(trial)==1
            tr=int(trial[0]);slot=fixed.get((m['sha256'],i));ident=sha(obj)
            if slot:
                assert (aliases[slot['task_alias']],slot['model'],slot['trial'],slot['source_record_sha256'])==(t,model,tr,ident)
                seen.add((m['sha256'],i))
            units[t].append({'source_file':name,'source_sha256':m['sha256'],'index':i,'model':model,'trial':tr,
                  'record_sha256':ident,'old_role':slot['role'] if slot else None,'ordinal':slot['ordinal'] if slot else None})
        archives.append({k:m[k] for k in ('path','url','sha256','bytes','git_blob_sha','commit_sha')})
    assert seen==set(fixed)
    plan=read(REF/'plan.json');rr=next(arr for arr in plan.values() if isinstance(arr,list) and arr and isinstance(arr[0],dict) and 'alias_query' in arr[0])
    ix={r['alias_query']:r for r in rr};assert len(ix)==len(rr)==94
    locked=read(REF/'reference.lock.json')['files'];assert str((REF/'labels.json').relative_to(REPO)) in locked
    result=[]
    for t in tasks:
        roster=units[t['source_task']];q=[r for r in roster if r['old_role']=='query'];s=[r for r in roster if r['old_role']=='support']
        assert len(s)==8 and len(q)==2 and {r['model'] for r in q}==set(MODELS)
        assert len({(r['model'],r['trial']) for r in roster})==12 and len(roster)==12
        tr={r['trial'] for r in q};assert tr.isdisjoint({r['trial'] for r in s})
        rest=[r for r in roster if not r['old_role']];assert len(rest)==2
        for r in rest:r['trial_quarantined']=r['trial'] in tr
        for z in t['reference']:
            x=ix[z['blind_query_alias']];assert x['alias_task']==t['task_alias'] and x['source_reference_packet_sha256']==z['sha256']
        result.append({'task':t['source_task'],'alias':t['task_alias'],'family':t['family'],'domain':t['source_task'].split('-')[1],
            'scene_sha256':t['source_scenario_opaque_sha256'],'generation':t['generation'],'source_model_counts':t['source_model_counts'],
            'existing_query_trials':sorted(tr),'fixed_ordinal_query_records':q,'registered_remaining':rest})
    deps=[SOURCE,FORMAL/'materials.lock.json',FORMAL/'role_index.json',FORMAL/'source_roles.json',FORMAL/'prepare.py',COHORT/'materials.lock.json',COHORT/'candidate_runs.json',PRIOR/'summary.json',PRIOR/'delivery.lock.json',PRIOR/'compare.py',EXP/'scale_v9_dev/policy_selector/selector.py',EXP/'scale_v9_dev/policy_selector/clauses.json',EXP/'scale_v1/select_pairs.py',REF/'plan.json',REF/'reference.lock.json',OUT/'register.py',OUT/'protocol.json']
    out={'stage':'Before decoding any of 94 candidate histories or any contrast check. Coordinates selected only by task, old role and fixed archive release. Existing 18 expanded metrics reused.',
       'archives':archives,'tasks':result,'root_relative_files':{str(p.relative_to(REPO)):h(p) for p in deps},
       'reference_plan_coverage':len(rr),'reference_output_hash_from_existing_lock_only':locked[str((REF/'labels.json').relative_to(REPO))]}
    write(OUT/'admission.lock.json',out,create)
    return out
if __name__=='__main__':
    register('--create' in sys.argv);print(h(OUT/'admission.lock.json'))
