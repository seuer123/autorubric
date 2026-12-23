"""Passive inventory. No model, ground-truth evaluation, or execution of source material."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]; REPO = EXP.parent
WORK = Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work')
sys.path.insert(0, str(EXP/'scale_v2_dev/source_expansion'))
from project_json import Document
from audit_banking import unpack, ORIGIN

def load(p): return json.loads(p.read_bytes())
def digest(b): return sha256(b).hexdigest()
def save(f,x):
    p=HERE/f; b=(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists() and p.read_bytes()!=b:raise ValueError('immutable file mismatch: '+str(p))
    if not p.exists():p.write_bytes(b)
def scalar(d,fields,name): return d.scalar(fields[name]) if name in fields else None
def words(s):return re.findall(r"[a-z]+|\d+",s.casefold())
def chunks(seq,k=5):return [tuple(seq[i:i+k]) for i in range(len(seq)-k+1)]
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def signature(seq):return digest(canonical(seq))
P=load(HERE/'protocol.json'); SUBS=P['submissions']
RAW='https://raw.githubusercontent.com/sierra-research/tau2-bench/'
ACTUAL_COMMIT=load(HERE/'source_commit_correction.lock.json')['observed_source_commit']
RELEASE_COMMIT=load(HERE/'policy_binding.lock.json')['release_tag_commit']
release_root=RAW+RELEASE_COMMIT+'/data/tau2/domains/'
EXP_META=load(EXP/'formal_v1/exposure.json'); QUEUE=load(EXP/'scale_v6_dev/prospective/queue.lock.json')
GROUP={t:g for g,ts in [('historical_development',EXP_META['original_tool_task_ids_with_prior_development_exposure']),
 ('historical_formal',EXP_META['original_tool_task_ids_consumed_for_this_frozen_comparison']),
 ('v6_development',[r['source_task'] for r in QUEUE['development']]),
 ('protected_38',[r['source_task'] for r in QUEUE['held_out_metadata_only']])] for t in ts}
assert Counter(GROUP.values())==dict(historical_development=54,historical_formal=47,v6_development=12,protected_38=38)
FAMILIES={r['task_id']:r['family_id'] for r in load(EXP/'scale_v1/tool/family_registry.json')['tasks']}
FULL=lambda dm,t:f'tau-{dm}-{t}'
protected=lambda dm,t:GROUP.get(FULL(dm,t))=='protected_38'
receipts={}; io_lock=threading.Lock(); attempts=Counter(); partial=Counter(); payload_bytes=0
def get(url):
    global payload_bytes
    for i in range(1+P['limits']['network_retries']):
        with io_lock: attempts[url]+=1
        block=bytearray()
        try:
            with urllib.request.urlopen(url,timeout=35) as r:
                declared=int(r.headers.get('Content-Length',0))
                if declared>P['limits']['per_object_max_bytes']: raise ValueError('object size cap')
                while True:
                    b=r.read(65536)
                    if not b:break
                    with io_lock:
                        payload_bytes+=len(b)
                        if payload_bytes>P['limits']['network_payload_max_bytes']:raise ValueError('network byte cap')
                    block.extend(b)
                    if len(block)>P['limits']['per_object_max_bytes']:raise ValueError('object size cap')
                if declared and len(block)!=declared:raise OSError('short response')
            raw=bytes(block)
            with io_lock:receipts[url]={'bytes':len(raw),'sha256':digest(raw)}
            return raw
        except (OSError,urllib.error.URLError) as err:
            with io_lock: partial[url]+=len(block)
            if i==P['limits']['network_retries']:raise
            time.sleep(0.5*(i+1))
def schema_fields(d,fs):
    ins=d.fields(fs['user_scenario'][0]); instr=ins['instructions']
    if d.raw[instr[0]]==34:return {'instructions':d.scalar(instr)}
    dct=d.fields(instr[0]);allowed=['reason_for_call','known_info','unknown_info','task_instructions']
    out={}
    for k in allowed:
        if k not in dct:continue
        seg=dct[k];c=d.raw[seg[0]]
        if c==34:out[k]=d.scalar(seg)
        elif c==91:
            vv=[d.scalar(x) for x in d.array(seg) if d.raw[x[0]]==34]
            out.update({f'{k}[{i}]':v for i,v in enumerate(vv)})
    return out
def spec_view(d,segments,dm):
    result={}; words_view={}
    for x in segments:
        fs=d.fields(x[0]);t=str(d.scalar(fs['id']))
        assert t not in result
        if protected(dm,t):
            result[t]=None
            continue
        vv=schema_fields(d,fs)
        sc=fs['user_scenario']
        result[t]={'raw_scenario_sha256':digest(d.raw[sc[0]:sc[1]]),
                   'normalized_instruction_fields_sha256':signature({k:words(v) for k,v in vv.items()})}
        words_view[t]={k:words(v) for k,v in vv.items()}
    return result,words_view
def old_profile(dm):
    meta=next(r for r in load(EXP/'scale_v1/tool/source_manifest.json') if r['path'].endswith('/gpt-4o-'+dm+'.json'))
    b=(WORK/'tau-dec-cache'/Path(meta['path']).name).read_bytes()
    assert digest(b)==meta['sha256']
    d=Document(b);orig={};ids=set()
    for seg in d.array((0,len(b))):
        f=d.fields(seg[0]); num=str(d.scalar(f['task_id']));ids.add(num)
        if GROUP.get(FULL(dm,num)) not in {'historical_development','historical_formal','v6_development'} or num in orig:continue
        info=d.fields(f['info'][0]);task=d.fields(info['task'][0])
        orig[num]=(words(d.scalar(task['instruction'])),words(d.scalar(task['user_id'])))
    return orig,ids,meta

def pub_profile(sub):
    u=RAW+P['metadata_commit']+'/web/leaderboard/public/submissions/'+sub+'/submission.json'
    d=Document(get(u)); f=d.fields();m=d.fields(f['methodology'][0]);tr=d.fields(f['trajectory_files'][0])
    return {'published_agent':scalar(d,f,'model_name'),'release':scalar(d,m,'tau2_bench_version'),'user':scalar(d,m,'user_simulator'),
            'date':scalar(d,f,'submission_date'),'declared_file_for_domain':{dm:scalar(d,tr,dm) for dm in P['scope']}}
def load_index(dm,sub):
    root=ORIGIN+'/submissions/'+sub+'/trajectories/'+dm+'/'
    u=root+'results.json'; d=Document(unpack(get(u)));f=d.fields();i=d.fields(f['info'][0]);a=d.fields(i['agent_info'][0]);sim=d.fields(i['user_info'][0]);env=d.fields(i['environment_info'][0])
    p={'domain':scalar(d,env,'domain_name'),'agent':scalar(d,a,'llm'),'user_simulator':scalar(d,sim,'llm'),'seed':scalar(d,i,'seed'),
       'trials':scalar(d,i,'num_trials'),'source_commit':scalar(d,i,'git_commit'),'language':scalar(d,i,'language'),'uri':u}
    sc,part=spec_view(d,d.array(f['tasks']),dm)
    prefix='submissions/'+sub+'/trajectories/'+dm+'/simulations/'
    lu=ORIGIN+'/?list-type=2&max-keys=1000&prefix='+urllib.parse.quote(prefix,safe='/')
    listing=ET.fromstring(get(lu));assert listing.findtext('{*}IsTruncated')=='false'
    listed={};obs={}
    for e in listing.findall('{*}Contents'):
        key=e.findtext('{*}Key');name=key.removeprefix(prefix)
        if re.fullmatch(r'[\da-f-]{36}\.json',name): listed[name[:-5]]=(ORIGIN+'/'+key,int(e.findtext('{*}Size')))
    for x in d.array(f['simulation_index']):
        row=d.fields(x[0]); idx=str(scalar(d,row,'task_id')); n=scalar(d,row,'trial');rid=scalar(d,row,'id')
        assert (idx,n) not in obs
        obs[idx,n]={'source':sub,'id':rid,'task':idx,'trial':n,'terminal':scalar(d,row,'termination_reason'),
                    'object':listed.get(rid)}
    pol=scalar(d,env,'policy'); p['embedded_policy_sha256']=digest(pol.encode());p['embedded_policy_normalized_sha256']=digest(' '.join(pol.split()).encode());p['embedded_policy_lines']=len(pol.splitlines());
    p.update(listed_records=len(listed),indexed_slots=len(obs),task_ids=len(sc))
    return p,sc,part,obs
STOP=set('you your are the a an of to this that if is and it would should want agent customer representative service name for my in with not know like have ask can will only just need them these any do whether some please now be as me i on two my tell say use mention provide instead give prefer about they from must all no call information otherwise always already so first then one also when their may him her by she he but which who most does product item order reservation flight be available refund store book want would other'.split())
def match(old,new):
    # Compare readable original scenarios against all other authorized candidates, never the held 38.
    og=defaultdict(set);ng=defaultdict(set)
    for tid,(w,_) in old.items():
        for t in chunks(w):og[t].add(tid)
    for tid,fields in new.items():
        for w in fields.values():
            for t in chunks(w):ng[t].add(tid)
    bynew={}
    for tid,fields in new.items():
        cand=defaultdict(list)
        for fld,seq in fields.items():
            for j,ngram in enumerate(chunks(seq)):
                if len(ng.get(ngram,()))!=1 or len(og.get(ngram,()))!=1 or not (set(ngram)-STOP):continue
                who=next(iter(og[ngram]));ow=old[who][0];positions=[n for n,k in enumerate(chunks(ow)) if k==ngram]
                for n in positions:cand[who].append((n,fld,j,ngram))
        hits={}
        allw=set(w for seq in fields.values() for w in seq)
        for who,(ow,namebits) in old.items():
            if any(ow==seq for seq in fields.values()) and sum(1 for v,_ in old.values() if v==ow)==1:
                hits[who]={'class':'exact_unique_normalized_full_instruction','full_hash':signature(ow)}
                continue
            pts=sorted(cand.get(who,[])); chosen=[];reason=None
            for x,y in combinations(pts,2):
                if abs(x[0]-y[0])>=5 and (x[1]!=y[1] or abs(x[2]-y[2])>=5) and x[3]!=y[3]:
                    chosen=[x,y];reason='two_disjoint_unique_five_word_phrases';break
            names=[n for n in namebits if n.isalpha() and len(n)>=2]
            if not reason and len(names)>=2 and set(names)<=allw:
                other=next((x for x in pts if not set(names)&set(x[3]) and len(set(x[3])-STOP)>=2),None)
                if other:
                    reason='synthetic_full_name_plus_separate_unique_five_word_phrase';chosen=[other]
            if reason:
                hits[who]={'class':reason,'witnesses':[dict(old_instruction_token_offset=a,new_field=b,new_token_offset=c,sha256=signature(k)) for a,b,c,k in chosen]}
        bynew[tid]=hits
    return bynew

def object_projection(job):
    dm,slot=job; t=slot['task']; assert not protected(dm,t)
    url,expected=slot['object']
    try:raw=get(url)
    except (OSError,urllib.error.URLError) as e:return {'source':slot['source'],'task':t,'domain':dm,'id':slot['id'],'error':type(e).__name__}
    assert len(raw)==expected
    d=Document(unpack(raw));f=d.fields()
    assert str(scalar(d,f,'task_id'))==t and all(scalar(d,f,k)==slot[v] for k,v in [('id','id'),('trial','trial'),('termination_reason','terminal')])
    hh=sha256();roles=Counter(); obs=Counter(); private=set()
    def add(v):hh.update(len(v).to_bytes(8,'big'));hh.update(v)
    for x in d.array(f['messages']):
        m=d.fields(x[0]);role=scalar(d,m,'role')
        if role not in ('assistant','user','tool'):continue
        if role=='tool' and (scalar(d,m,'id') in private or scalar(d,m,'tool_call_id') in private or scalar(d,m,'name')=='think'):continue
        p=[];c=m.get('content')
        if c and d.raw[c[0]]==34:
            v=d.raw[c[0]:c[1]]
            if not re.search(rb'<(?:antml:)?(?:think|reasoning)',v,re.I) and v!=b'""':p.append(v)
        cs=m.get('tool_calls')
        if cs and d.raw[cs[0]]==91:
            for y in d.array(cs):
                cf=d.fields(y[0]);name=scalar(d,cf,'name')
                if name=='think':
                    cid=scalar(d,cf,'id')
                    if cid:private.add(cid)
                    continue
                if not name:continue
                for k in ('name','arguments'):
                    if k in cf:
                        a,b=cf[k];p.append(d.raw[a:b])
                obs['calls']+=1
        if p:
            roles[role]+=1;add(role.encode())
            for val in p:add(val)
    return {'id':slot['id'],'domain':dm,'task':t,'source':slot['source'],'trial':slot['trial'],'role':'Q' if slot['trial']==2 else 'S',
            'terminal':slot['terminal'],'native_sha256':digest(raw),'bytes':len(raw),'visible_sha256':hh.hexdigest(),
            'counts':dict(roles),'calls':obs['calls'],'source_uri':url}
def main():
    for rel,val in load(HERE/'protocol.lock.json')['files'].items():assert digest((REPO/rel).read_bytes())==val
    params={s:pub_profile(s) for s in SUBS}
    assert all(v['release']=='1.0.1' and v['user']=='gpt-5.2' and v['date']=='2026-02-26' for v in params.values())
    final=[]; jobs=[]; domaininfo={}; object_rows=[]
    for dm in P['scope']:
        old,old_ids,oldmeta=old_profile(dm)
        old_used={k.split('-')[-1] for k,v in GROUP.items() if k.split('-')[1]==dm and v!='protected_38'}
        assert set(old)==old_used
        with ThreadPoolExecutor(2) as ex: idx=list(ex.map(lambda sub:load_index(dm,sub),SUBS))
        a,b=idx; assert len({p[0]['agent'] for p in idx})==2
        for p,*_ in idx:assert p['domain']==dm and p['trials']==4 and p['seed']==300 and p['source_commit']==ACTUAL_COMMIT and p['user_simulator']=='gpt-5.2'
        task_uri=release_root+dm+'/tasks.json'; raw=get(task_uri); pub=Document(raw)
        pubsc,pubparts=spec_view(pub,pub.array((0,len(raw))),dm)
        su=release_root+dm+'/split_tasks.json';sp=json.loads(get(su))
        pu=release_root+dm+'/policy.md';policy=get(pu)
        policy_sections=[s.lstrip('# ').strip() for s in policy.decode().splitlines() if s.startswith('#')]
        nset=set(a[1])|set(b[1]); hits=match(old,a[2])
        allslots=[]
        for t in sorted(nset,key=lambda v:(not v.isdigit(),int(v) if v.isdigit() else v)):
            gid=FULL(dm,t); hold=protected(dm,t)
            group=GROUP.get(gid,'other_original_id_not_in_the_113_or_38' if t in old_ids else 'no_same_id_in_old_archive')
            six=[ix[3].get((t,k)) for ix in idx for k in (0,1,2)]
            eight=[ix[3].get((t,k)) for ix in idx for k in range(4)]
            complete=all(z and z['object'] for z in eight) and len({z['id'] for z in eight if z})==8
            sixok=all(z and z['object'] for z in six) and len({z['id'] for z in six if z})==6
            # Compare field-normalized public task vs recording because the raw JSON is serialized with different whitespace.
            same=None if hold else t in a[1] and a[1].get(t)==b[1].get(t)
            binds=None if hold else t in pubsc and t in a[1] and a[1][t]['normalized_instruction_fields_sha256']==pubsc[t]['normalized_instruction_fields_sha256']
            h=hits.get(t,{})
            if hold:label='protected_same_id_lineage_only'
            elif len(h)==1:label='confirmed_overlap_with_used_unique_signature'
            elif len(h)>1:label='ambiguous_multiple_predecessors'
            elif t in old_ids:label='same_legacy_id_lineage_only'
            else:label='unproven_no_exact_match'
            if not hold and same and sixok:
                jobs.extend((dm,z) for z in six)
            for z in eight:
                if z:allslots.append(z)
            final.append(dict(domain=dm,task=t,prior_same_id_group=group,same_id_prior_family_id=FAMILIES.get(gid),
                original_archive_had_same_id=t in old_ids,official_release_split_memberships=[k for k,v in sp.items() if isinstance(v,list) and t in set(map(str,v))],
                both_release_indices_agree_on_scenario_bytes=same,eligible_release_scenario_sha256=None if hold or t not in a[1] else a[1][t]['raw_scenario_sha256'],
                scenario_instructions_match_official_tag_task=binds,
                instruction_fields_sha256=None if hold or t not in a[1] else a[1][t]['normalized_instruction_fields_sha256'],
                both_four_trials_and_objects_listed=bool(complete),indexed_4S2Q=bool(sixok),cross_version_status=label,
                matched_used_id=next(iter(h)) if len(h)==1 else None,matched_prior_group=GROUP.get(FULL(dm,next(iter(h)))) if len(h)==1 else None,
                matched_prior_family=FAMILIES.get(FULL(dm,next(iter(h)))) if len(h)==1 else None,signature_evidence=h,verified_new=False))
        domaininfo[dm]={'profiles':[z[0] for z in idx],'historical_gpt_archive':oldmeta,'number_of_old_ids':len(old_ids),'allowed_old_ids_decoded':len(old),
            'opaque_only_fields_held_ids':sum(protected(dm,t) for t in nset),'unique_old_ids':sorted(old_ids,key=int),'public_task_definition':task_uri,
            'public_policy_source':pu,'policy_sha256':digest(policy),'policy_headings':policy_sections,
            'release_tag_commit':RELEASE_COMMIT,'runtime_commit_publicly_resolved':False,
            'both_agents_have_exact_same_recorded_policy':a[0]['embedded_policy_sha256']==b[0]['embedded_policy_sha256'],
            'recorded_policy_exactly_matches_published_tag_bytes':a[0]['embedded_policy_sha256']==digest(policy) and b[0]['embedded_policy_sha256']==digest(policy),
            'recorded_policy_matches_published_tag_whitespace_normalized':all(ix[0]['embedded_policy_normalized_sha256']==digest(' '.join(policy.decode().split()).encode()) for ix in idx),
            'policy_binding':'Run index contains actual normative text under environment_info.policy. Compare both recordings against the version tag. The runtime commit is reported but publicly unavailable.',
            'split_source':su,'split_counts':{k:len(v) for k,v in sp.items() if isinstance(v,list)},
            'public_task_ids':len(pubsc),'indexed_but_missing_public_ids':sorted(nset-set(pubsc)),'public_but_unindexed_ids':sorted(set(pubsc)-nset),
            'warn_if_official_file_contains_other_domains':False,'projected_index':allslots}
    print('index',Counter((r['domain'],r['cross_version_status']) for r in final),'object jobs',len(jobs),flush=True)
    print('network target',sum(x['object'][1] for _,x in jobs),flush=True)
    assert sum(x['object'][1] for _,x in jobs)+payload_bytes<P['limits']['network_payload_max_bytes']
    with ThreadPoolExecutor(P['limits']['parallel_requests']) as e:
        for n,r in enumerate(e.map(object_projection,jobs),1):
            object_rows.append(r)
            if n%200==0:print('projected',n,'of',len(jobs),flush=True)
    grouped=defaultdict(list)
    for r in object_rows:grouped[r['domain'],r['task']].append(r)
    for r in final:
        rows=grouped[r['domain'],r['task']]; valid=[x for x in rows if not x.get('error')]
        if r['prior_same_id_group']=='protected_38':why='protected_metadata_only'
        elif len(valid)!=6:why='missing_individual_objects_or_scenario_unconfirmed'
        elif any(len({x[k] for x in valid})!=6 for k in ['id','native_sha256','visible_sha256']):why='duplicate_source_or_visible_trace'
        elif any(x['terminal']!='user_stop' or not x['calls'] or not all(x['counts'].get(k) for k in ('tool','user','assistant')) for x in valid):why='incomplete_or_without_visible_service_interaction'
        else:why='verified_4S2Q'
        r['role_verification']=why;r['projected_records']=len(valid)
    urls=[x['source_uri'] for x in object_rows if 'source_uri' in x];single_set=set(urls)
    resources={'successful_url_payload_bytes':sum(x['bytes'] for x in receipts.values()),'unique_object_bytes':sum(receipts[u]['bytes'] for u in single_set),
       'url_success_count':len(receipts),'unique_individual_objects_obtained':len(single_set),'all_network_payload_bytes_counted':payload_bytes,
       'network_attempts':sum(attempts.values()),'retries_count_by_url':{u:n-1 for u,n in attempts.items() if n>1},
       'incomplete_payload_bytes_by_url':dict(partial),'historical_cache_bytes_read':sum(x['historical_gpt_archive']['bytes'] for x in domaininfo.values()),
       'preflight_extra_two_index_reads_bytes':29764+47381,'preflight_head_only_requests':6,'source_code_executions':0,'model_calls':0,
       'network_accounting_note':'Payload bytes from this collector only; preliminary successful schema probe also fetched the two Claude indices (77,145 bytes) and made six HEADs. HTTP/TLS overhead outside payload unavailable; old protected sections in shared archives/index were lexically skipped.'}
    byservice={}
    for dm in P['scope']+['all_services']:
        subset=[r for r in final if dm=='all_services' or r['domain']==dm]
        def counts(k):return dict(Counter(r[k] for r in subset))
        byservice[dm]={'tasks':len(subset),'source_index_both_four_trials':sum(r['both_four_trials_and_objects_listed'] for r in subset),
           'indexed_4S2Q':sum(r['indexed_4S2Q'] for r in subset),'overlap_evidence':counts('cross_version_status'),'structural':counts('role_verification'),
           'old_id_group':counts('prior_same_id_group'),'normalized_task_binding_confirmed':sum(r['scenario_instructions_match_official_tag_task'] is True for r in subset),
           'confirmed_overlap_also_4S2Q':sum(r['matched_used_id'] is not None and r['role_verification']=='verified_4S2Q' for r in subset),
           'confirmed_overlap_prior_groups':dict(Counter(r['matched_prior_group'] for r in subset if r['matched_used_id'] is not None)),
           'confirmed_overlap_known_families':sorted({r['matched_prior_family'] for r in subset if r['matched_prior_family']}),
           'confirmed_overlap_structural_known_families':sorted({r['matched_prior_family'] for r in subset if r['matched_prior_family'] and r['role_verification']=='verified_4S2Q'}),
           'same_id_legacy_ids_with_families':sorted({r['same_id_prior_family_id'] for r in subset if r['same_id_prior_family_id']}),
           'verified_new_scenarios':0,'verified_new_families':0}
    save('inventory.json',{'submissions':params,'sources':domaininfo,'tasks':final})
    save('individual_receipts.json',{'rows':object_rows})
    save('sources.json',{'receipts':receipts,'resources':resources})
    save('results.json',{'protocol_sha256':digest((HERE/'protocol.lock.json').read_bytes()),'by_service':byservice,'resources':resources,
           'field_scope':'Archived old used-task number, instruction, synthetic user_id, no old traj or reference. New indices release/model/user/runtime, task/trial/terminal/record identity; nonprotected public user scenario reason_for_call, known_info, unknown_info, task_instructions for deterministic matching. Recorded embedded runtime policy, release-tag policy and split; unconstrained simulation content only hashed by visible role/name/argument/message structure after removing system/private fields. Protected 38: numbers, trial metadata and object existence only.',
           'cannot_infer':'Without preexisting independent crosswalk/known distinct scenario, numeric IDs or text mismatch and previously unclassified IDs cannot establish new tasks. Protected 38 receive no content-based comparison. Repeated model runs can probe conditional behavior on reused tasks; they cannot enlarge independent-task or family n.'})
    print('complete',byservice['all_services'],resources['successful_url_payload_bytes'],flush=True)
if __name__=='__main__':main()
