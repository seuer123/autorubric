"""Authenticated six-case static material release restricted to the preregistered IDs."""
from collections import Counter,defaultdict
from contextlib import ExitStack
import re,time,zipfile
from receipts import HERE,STATE,EXP,V19,V17,READ,WRITE,source,historical,inspect_redaction,parse_public,read,sha,store
REG='928d1baf8d78312d834b49e2acc9dab5e9c9ca46fd200c48099e1fd5aa3f538f'
NUMBERS=['43','142','57','38','16','107']
GOALS={
 'change_flight':r'\b(?:chang(?:e|ing)|reschedul\w*|rebook\w*|switch\w*|mov(?:e|ing)|earlier flight)\b',
 'cancel':r'\bcancel\w*\b','delay':r'\bdelay\w*\b','earlier':r'\bearl(?:y|ier)\b','insurance':r'\binsur\w*\b',
 'baggage':r'\b(?:bags?|baggage|luggage)\b','jury':r'\bjury\b','fee':r'\b(?:fees?|waiv\w*|penalt\w*)\b',
 'price_change':r'\b(?:cheaper|fare difference|less expensive|price difference)\b'}
def tags(text):return {k for k,pattern in GOALS.items() if re.search(pattern,text,re.I)}
def approved():
    lock=STATE/'registration.lock.json';assert sha(lock)==REG
    for rel,h in read(lock)['files_relative_experiments'].items():assert sha(EXP/rel)==h,rel
    r=read(STATE/'roster.json');released=r['released_tasks'];reserve=r['protected_tasks']
    assert [s.split('-',1)[0] for s in released]==NUMBERS and len(set(released))==6 and len(reserve)==14 and set(released).isdisjoint(reserve)
    by={r['task']:r for r in r['all_candidate_tasks']};return [by[t] for t in released]
def requested_anchor(turns,signature):
    user_before=[];user_after=[];mutation=False;obj=None
    for actor,msg,calls in turns:
        if actor=='user' and msg:
            user_after.append(msg)
            if not mutation:user_before.append(msg)
        for name,a,v in calls:
            if name in READ and source.sig([name,a,v])==signature and READ[name] in a:obj=str(a[READ[name]])
            if WRITE.match(name):mutation=True
    def mentioned(text):return bool(obj and re.search(r'(?<!\w)'+re.escape(obj)+r'(?!\w)',text,re.I))
    return {'object_named_before_first_write':mentioned(' '.join(user_before)),'object_named_anywhere_by_user':mentioned(' '.join(user_after))}
def intake():
    start=time.monotonic();cpu=time.process_time();released=approved()
    meta=read(V17/'sources.json');tree=source.CACHE/'tree.json'
    assert sha(tree)==meta['tree']['sha256'];files=read(tree);assert files['sha']==source.REV and not files['truncated']
    blobs={k['path']:k['sha'] for k in files['tree']};whitelist=historical.whitelist()
    support={};checks={};events={};counts=Counter();all_raw=set();all_vis=set();all_proj=set()
    with ExitStack() as stack:
        archives={sub:stack.enter_context(zipfile.ZipFile(historical.archive_path(sub))) for sub in (48,51)}
        for card in released:
            t=card['task'];record={};anchor_by={};identity={};texts={};evidence={};support[t]={};intents={};meta_by={};user_summ={}
            taskdef=f'state_bench/domains/travel/tasks/{t}.json';fixture=f'state_bench/domains/travel/task_envs/{t}.json'
            assert blobs[taskdef]==card['task_blob'] and blobs[fixture]==card['fixture_blob']
            role_source=card['roles'];assert [len(role_source[r]) for r in ('support','query')]==[8,2]
            for partition in ['support','query']:
                for r in role_source[partition]:
                    sub,trial=r['submission'],r['trial'];slot=r['id'];assert slot==f'{sub}-{trial}'
                    assert (trial in (1,2,3,4))==(partition=='support') and (trial==5)==(partition=='query')
                    assert re.search(rf'(^|/)travel/run{trial}/{re.escape(t)}\.json$',r['member'].replace(chr(92),'/'))
                    blob=archives[sub].read(r['member'])
                    turns,anchors,eby,ident=parse_public(blob,t,r,whitelist)
                    assert ident['protocol']==r['protocol'] and ident['simulator_prompt_hash']==r['simulator_prompt_hash']
                    assert ident['first_public_user_sha256']==r['first_user_sha256'] and ident['terminal_marker']==r['terminal_marker']
                    assert sorted(anchors)==sorted(r['prior_read_sha256']) and r['unresolved']==0
                    assert len(turns)==r['public_turns'] and dict(Counter(n for _,_,cs in turns for n,a,v in cs))==r['calls']
                    pack=historical.projected(turns,slot if partition=='support' else 'current')
                    pii=inspect_redaction(turns,pack)
                    assert list(eby)==[e[0] for e in pack['events']]
                    proj_sha=source.sig(pack['events']);assert len(set(eby))==len(eby)
                    assert all(r[k] not in seen for k,seen in [('raw_sha256',all_raw),('visible_sha256',all_vis)]) and proj_sha not in all_proj
                    all_raw.add(r['raw_sha256']);all_vis.add(r['visible_sha256']);all_proj.add(proj_sha)
                    user=[m for role,m,_ in turns if role=='user' and m]
                    start_tags=tags(user[0]);user_tags=tags(' '.join(user));intents[slot]=(start_tags,user_tags)
                    for event,role,value in pack['events']:eby[event]['projected_event_sha256']=source.sig([event,role,value])
                    if partition=='support':support[t][slot]=pack
                    record[slot]={'partition':partition,'submission':sub,'trial':trial,'member':r['member'],'source_model':r['model'],'raw_sha256':r['raw_sha256'],'raw_bytes':len(blob),'visible_sha256':r['visible_sha256'],'projected_events_sha256':proj_sha,'projected_events':len(eby),'projected_bytes':len(historical.pack(pack).encode()),'first_public_user_sha256':ident['first_public_user_sha256'],'terminal_marker':ident['terminal_marker'],'privacy_checks':pii}
                    anchor_by[slot]=anchors;user_summ[slot]={sig:requested_anchor(turns,sig) for sig in anchors};events.setdefault(t,{})[slot]=eby
                    meta_by[slot]=ident;counts[partition]+=1;counts['opened_member_bytes']+=len(blob)
            common=set.intersection(*(set(z) for z in anchor_by.values()));assert len(common)==1
            common_anchor=common.pop();model_names={r['source_model'] for r in record.values()};assert model_names=={'gpt-5.4','gpt-5.4-nano'}
            assert {r['terminal_marker'] for r in record.values() if r['partition']=='query'}=={True}
            assert len({z['protocol'] for z in meta_by.values()})==len({z['simulator_prompt_hash'] for z in meta_by.values()})==1
            early_common=sorted(set.intersection(*(z[0] for z in intents.values())))
            any_common=sorted(set.intersection(*(z[1] for z in intents.values())))
            table={slot:{'anchor_events':r[common_anchor],**user_summ[slot][common_anchor]} for slot,r in anchor_by.items()}
            checks[t]={'roles':record,'source_task_definition':{'path':taskdef,'git_blob':blobs[taskdef]},'source_fixture':{'path':fixture,'git_blob':blobs[fixture]},'canonical_task_id_agreement':True,'native_protocol':next(iter(meta_by.values()))['protocol'],'simulator_prompt_hash':next(iter(meta_by.values()))['simulator_prompt_hash'],'distinct_opening_texts':len({z['first_public_user_sha256'] for z in meta_by.values()}),'common_prewriteread_sha256':common_anchor,'anchor_by_role':table,'shared_initial_user_vocabulary':early_common,'shared_any_user_vocabulary':any_common,'intent_tags_by_role':{k:{'first':sorted(p[0]),'all_user':sorted(p[1])} for k,p in intents.items()},'public_digest_headers_per_role':{k:z['explicit_public_source_digest_headers'] for k,z in meta_by.items()},'material_admitted':True,'matched_native_reads_all_roles':10,'full_initial_state_equivalence':'unverified','policy':'Public task IDs match both runs and resolve to a shared upstream task and fixture git blob. First-turn paraphrases and public-vocabulary aggregates do not by themselves establish an identical full user agenda or realized simulator state.'}
            print(t.split('-',1)[0],len(record),len(common_anchor),checks[t]['distinct_opening_texts'],early_common,any_common,flush=True)
    store('supports.json',support);store('role_evidence.json',{'tasks':checks,'whitelist_sha256':meta['domain_files']['state_bench/domains/travel/tools.py']['sha256'],'source_commit':source.REV,'archive_sha256':{k:v['sha256'] for k,v in meta['archives'].items()},'summary':{'registered':6,'support':counts['support'],'query_status_only':counts['query'],'native_member_bytes':counts['opened_member_bytes'],'distinct_raw_members':len(all_raw),'distinct_visible':len(all_vis),'distinct_projected_events':len(all_proj),'protected_members_accessed':0,'query_text_stored':False},'intent_screen':GOALS});store('event_hashes.json',events)
    if not (HERE/'costs.json').exists():store('costs.json',{'wall_seconds':round(time.monotonic()-start,5),'cpu_seconds':round(time.process_time()-cpu,5),'model_calls':0,'network_download_bytes':0,'opened_decompressed_member_bytes':counts['opened_member_bytes'],'notes':'Whole cached ZIP-byte digest verified once per archive; unzipped only 60 allowlisted members.'})
    names=['receipts.py','materials.py','supports.json','role_evidence.json','event_hashes.json','costs.json']
    return store('materials.lock.json',{'files':{n:sha(HERE/n) for n in names},'registration_sha256':REG,'pinned_code':{str(p.relative_to(EXP)):sha(p) for p in (V17/'audit.py',V17/'sources.json',V19/'support.py',EXP/'scale_v2_dev/source_expansion/project_json.py')},'phase':'six preassigned source-admission cases only'})
if __name__=='__main__':print(intake())
