"""Fetch only registered public descriptions and three Support message objects per task."""
import argparse,json,re
from concurrent.futures import ThreadPoolExecutor
from structure import HERE,BASE,SCANNER,PRE_SEAL,digest,enc,pretty,store,candidates,scanner,project

REG='a23f712c8eef57b7389db80f41a3be753d6345ee28c406d2577348db461b911b';SLOTS=('S1','S2','S3');HEX=r'[a-f0-9]{40}'

def bound(reg):
    assert reg==REG;raw=(BASE/'registration.lock.json').read_bytes();assert digest(raw)==reg;l=json.loads(raw);m=(BASE/'registration.json').read_bytes();assert digest(m)==l['files']['registration.json'];manifest=json.loads(m);prior=candidates();tasks=manifest['tasks'];assert len(tasks)==6
    pref={x['task']:x for x in prior['tasks']};assert {x['task'] for x in tasks}==pref.keys()
    for t in tasks:
        key=t['task'];p=pref[key];assert t['opaque_task']==p['opaque_task'] and re.fullmatch(r'm-[a-f0-9]+',t['opaque_task']);pr=t['prompt'];p0=p['definition_files']['description.md'];assert all(pr[k]==p0[k] for k in ('git_blob','bytes','path')) and pr['repository']==prior['source_repository_by_key']['harness'] and pr['revision']==prior['source_revision_by_key']['harness'];assert pr['path']==f'tasks/filesystem/standard/{key.split("/",1)[1].replace("__","/")}/description.md'
        for s in SLOTS:
            x=t['roles'][s];x0=p['roles'][s];assert all(x[k]==x0[k] for k in ('git_blob','bytes','path','provider','model'));assert x['repository']==prior['source_repository_by_key']['spec'] and x['revision']==prior['source_revision_by_key']['spec'];assert x['path']==f'verified/trajectories/{x["model"]}/{key}/messages.json'
        assert len({t['roles'][s]['provider'] for s in SLOTS})==len({t['roles'][s]['git_blob'] for s in SLOTS})==3
    return tasks,digest(m)

def source(t,slot,sc):
    assert slot in ('prompt',*SLOTS);meta=t['prompt'] if slot=='prompt' else t['roles'][slot];return sc.fetch((meta['repository'],meta['revision'],meta))

def safe_failure(stage,e):
    allowed={'source_git_blob_mismatch','source_redirect','unbounded_artifact','expected_array','bad_json_member'}
    return {'status':'failed','stage':stage,'reason':str(e) if str(e) in allowed else type(e).__name__}

def handle(t,slot,sc,pr,pinfo):
    r=t['roles'][slot];out={'task':t['task'],'opaque_task':t['opaque_task'],'slot':slot,'provider':r['provider'],'source_git_blob':r['git_blob'],'source_bytes':r['bytes'],**pinfo};stage='source'
    try:
        raw=source(t,slot,sc);out.update(source_sha256=digest(raw),source_bytes_verified=len(raw));stage='native_projection';b,q=project(raw,pr,sc);out.update(q)
        proof={'registration_sha256':REG,'source_git_blob':r['git_blob'],'task_opaque':t['opaque_task'],'slot':slot,'source_sha256':out['source_sha256'],'prompt_git_blob':out['prompt_git_blob'],'events':b};body=pretty(proof);p=HERE/'bindings'/t['opaque_task']/(slot+'.json');store(p,body)
        out.update(status='ok' if q['public_prompt_prefix_match'] else 'prompt_mismatch',bindings=str(p.relative_to(BASE)),bindings_sha256=digest(body))
    except Exception as e:out.update(safe_failure(stage,e))
    return out

def task(t,sc):
    info={'prompt_git_blob':t['prompt']['git_blob'],'prompt_bytes':t['prompt']['bytes']}
    try:raw=source(t,'prompt',sc);pr=raw.decode();info.update(prompt_sha256=digest(raw),prompt_utf8_trim_sha256=digest(pr.strip().encode()))
    except Exception as e:
        return [{'task':t['task'],'opaque_task':t['opaque_task'],'slot':s,'source_git_blob':t['roles'][s]['git_blob'],'source_bytes':t['roles'][s]['bytes'],**info,**safe_failure('prompt',e)} for s in SLOTS]
    with ThreadPoolExecutor(max_workers=3) as pool:
        fs=[pool.submit(handle,t,s,sc,pr,info) for s in SLOTS];out=[v.result() for v in fs]
    print(t['opaque_task'],[(r['slot'],r['status'],r.get('native_calls'),r.get('linked_native_receipts')) for r in out],flush=True);return out

def main(reg):
    entries,mhash=bound(reg);sc=scanner();rows=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs=[pool.submit(task,t,sc) for t in entries]
        for j in jobs:rows.extend(j.result())
    summary={}
    for t in entries:
        group=[r for r in rows if r['task']==t['task']];summary[t['task']]={'opaque_task':t['opaque_task'],'prompt_bytes':t['prompt']['bytes'],'verified_prompt_bytes':group[0]['prompt_bytes'] if group[0].get('prompt_sha256') else 0,'registered_support_bytes':sum(r['source_bytes'] for r in group),'verified_support_bytes':sum(r.get('source_bytes_verified',0) for r in group),'parsed_support_roles':sum('native_calls' in r for r in group),'exact_public_prefix_roles':sum(r.get('public_prompt_prefix_match',False) for r in group),'all_roles_identical_complete_user_text':len(group)==3 and all(r.get('wrapped_prompt_digests') for r in group) and len({tuple(r['wrapped_prompt_digests']) for r in group})==1,'all_linked_roles':sum(r.get('all_observed_calls_have_one_receipt',False) for r in group),'distinct_ordered_operation_shapes':len({r['ordered_native_operation_sha256'] for r in group if 'ordered_native_operation_sha256'in r}),'distinct_ordered_data_bearing_executions':len({r['ordered_data_bearing_execution_sha256'] for r in group if 'ordered_data_bearing_execution_sha256' in r})}
    out={'scope':'development structural admission; supports only, no decisions on endpoint truth or role eligibility','registration_sha256':reg,'registration_json_sha256':mhash,'metadata_source_lock_sha256':PRE_SEAL,'pinned_scanner_sha256':SCANNER,'source_cost_successful_bytes':sum(x['verified_prompt_bytes']+x['verified_support_bytes'] for x in summary.values()),'tasks':summary,'rows':rows,'query_bodies_read':0,'grades_fixtures_or_evaluator_bodies_read':0,'model_calls':0};store(HERE/'manifest.json',pretty(out));return out
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--registration-sha',required=True);args=a.parse_args();main(args.registration_sha)
