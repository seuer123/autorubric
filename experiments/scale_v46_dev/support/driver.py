"""Run only on 40 sealed Support sources. Every slot gets a final state, including projection failures."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import argparse,json,time
from urllib.error import HTTPError,URLError
from provenance import BASE,HERE,KEYS,ARCHIVE_SHA,common,compact,pretty,sha,store,prior_inventory,support_source,prompt_source
from projection import native_struct,verify_view

SAFE_ERRORS={'Published prompt was not matched in an origin-bound receipt','The address-only role packet did not fit the shared cap','Expansion exceeds the registered cap','Wrong source bytes or Git object','Native event IDs are not strictly increasing','Expected a list of native events','Unexpected source redirect'}

def failure(stage,e):
    kind=str(e) if str(e) in SAFE_ERRORS else 'assertion mismatch' if isinstance(e,AssertionError) else type(e).__name__
    return {'status':'failed','failure_stage':stage,'failure_reason':kind}

def fetch(sh,loc,kind,t):
    for i in range(3):
        try:return sh.source(loc,kind,t)
        except (HTTPError,URLError,TimeoutError) as e:
            if i==2 or isinstance(e,HTTPError) and e.code not in (408,429,500,502,503,504):raise
            time.sleep(1+i)

def role(sh,t,slot,src,ix,prompt,pp):
    row={'task':t,'slot':slot,'source_role':slot,'source_provider':ix['provider'],'source_git_blob':src['blob'],'source_tree':ix['tree'],'registered_compressed_bytes':src['size'],'prompt_git_blob':pp['blob'],'prompt_sha256':pp['source_sha256'],'public_prompt_bytes':pp['size']};stage='source_fetch'
    try:
        hist,pf=fetch(sh,src,'trace',t);row.update(source_sha256=pf['source_sha256'],source_compressed_bytes=src['size'],source_decoded_bytes=pf['decoded_bytes'],source_decoded_sha256=pf['decoded_sha256']);stage='native_structure';proof,quality=native_struct(hist);row.update(quality)
        stage='shared_projection';output=sh.project(t,slot,prompt,hist);stage='verify_citations';ns=verify_view(sh,hist,output,prompt,proof);assert output['task']==t and output['slot']==output['view']['id']==slot
        stage='write';b=compact(output);assert b==sh.compact(output) and len(b)<=56000;l=HERE/'packets'/t/(slot+'.json');store(l,b);bf=HERE/'bindings'/t/(slot+'.json');ew=compact({'source_git_blob':src['blob'],'events':proof});store(bf,ew)
        row.update(status='ok',packet=str(l.relative_to(BASE)),evidence=str(bf.relative_to(BASE)),packet_sha256=sha(b),evidence_sha256=sha(ew),objective_sha256=sha(output['objective'].encode()),normalized_prompt_sha256=ns,origin_bound_prompt_readback_ids=output['protocol']['same_task_prompt_receipts'],clipped_payloads=output['protocol']['clipped_payloads'],compact_bytes=len(b),event_count=len(proof))
    except Exception as e:row.update(failure(stage,e))
    return row

def run_task(sh,t,roles,allowed,lookup):
    pl=prompt_source(t,roles['prompt'],allowed);bases={s:support_source(t,s,roles[s],allowed,lookup) for s in ('S1','S2','S3','S4')}
    try:txt,pf=fetch(sh,pl,'prompt',t)
    except Exception as e:
        why=failure('public_prompt_fetch',e);return [{'task':t,'slot':s,'source_role':s,'source_provider':ix['provider'],'source_git_blob':src['blob'],'registered_compressed_bytes':src['size'],'prompt_git_blob':pl['blob'],**why} for s,(src,ix) in bases.items()]
    with ThreadPoolExecutor(max_workers=4) as pool:
        fs=[pool.submit(role,sh,t,s,src,ix,txt,pf) for s,(src,ix) in bases.items()];rows=[f.result() for f in fs]
    print(t,len([r for r in rows if r['status']=='ok']),[(r['slot'],r['failure_stage'],r['failure_reason']) for r in rows if r['status']=='failed'],flush=True);return rows

def assignments(reg):
    lock=(BASE/'registration.lock.json').read_bytes();assert sha(lock)==reg
    remain=json.loads(lock)['files'];m=(BASE/'registration.json').read_bytes();assert sha(m)==remain['registration.json'];t=json.loads(m)['tasks'];assert len(t)==len({x['task'] for x in t})==10
    allowed={}
    for x in t:
        s=x['support'];assert set(s)=={'S1','S2','S3','S4'} and len({e['blob'] for e in s.values()})==4 and len({e['provider'] for e in s.values()})==4
        allowed[x['task']]={'prompt':x['prompt'],**s}
    return allowed,sha(m)

def main(rhash):
    # No remote call is made until the exposure file, role counts and the complete immutable source index pass.
    allowed,mh=assignments(rhash);protect,lookup=prior_inventory();assert set(allowed)<=protect;sh=common()
    for t,x in allowed.items():
        prompt_source(t,x['prompt'],allowed)
        for s in ('S1','S2','S3','S4'):support_source(t,s,x[s],allowed,lookup)
    rows=[]
    with ThreadPoolExecutor(max_workers=2) as p:
        fut=[p.submit(run_task,sh,t,roles,allowed,lookup) for t,roles in allowed.items()]
        for f in fut:rows.extend(f.result())
    for r in rows:
        if 'action_kinds' in r:r['native_action_sequence_sha256']=sha(compact(r['action_kinds']))
    groups={}
    for t in allowed:
        tr=[r for r in rows if r['task']==t];seq=[r['native_action_sequence_sha256'] for r in tr if 'native_action_sequence_sha256' in r]
        groups[t]={'successes':sum(r['status']=='ok' for r in tr),'native_action_sequences_observed':len(seq),'distinct_native_action_sequence_sha256':len(set(seq)),'source_provider_count':len(set(r['source_provider'] for r in tr)),'public_prompt_received_bytes':next((r['public_prompt_bytes'] for r in tr if 'public_prompt_bytes' in r),0)}
    rows.sort(key=lambda r:(r['task'],r['slot']));doc={'registration_sha256':rhash,'registration_json_sha256':mh,'projection_sha256':ARCHIVE_SHA,'scope':'support','rows':rows,'tasks':groups,'success_count':sum(r['status']=='ok' for r in rows),'full_downloaded_payload_bytes':sum(r.get('source_compressed_bytes',0) for r in rows)+sum(x['public_prompt_received_bytes'] for x in groups.values()),'received_compressed_trace_bytes':sum(r.get('source_compressed_bytes',0) for r in rows),'evaluation_body_reads':0,'query_body_reads':0,'model_calls':0};store(HERE/'manifest.json',pretty(doc));return doc
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--registration-sha',required=True);a=p.parse_args();m=main(a.registration_sha);print('All registered slots:',len(m['rows']),'ready:',m['success_count'])
