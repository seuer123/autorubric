"""Offline, outcome-blind census of Snorkel original API trials, and model-isolated capacity."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import json,re,sys
import duckdb

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V8=EXP/'scale_v8_dev/airline_retail_inventory'
sys.path.insert(0,str(V8))
from catalog import Document,old_profile,match,words,signature,GROUP,FULL

def read(p):return json.loads(p.read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()
def stable(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def H(x):return sha256(stable(x)).hexdigest()
def save(name,x,create):
    p=HERE/name;b=(json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
    if create and not p.exists():p.write_bytes(b)
    if p.read_bytes()!=b:raise ValueError(name+' differs')
def normal(v):
    if isinstance(v,dict):return {k:normal(a) for k,a in v.items() if a is not None}
    if isinstance(v,list):return list(map(normal,v))
    return v
def fields(s):
    return {k:words(v) for k,v in s['instructions'].items() if k in ('reason_for_call','known_info','unknown_info','task_instructions') and isinstance(v,str)}

def release():
    p=HERE/'verified_tasks.json';src=read(HERE/'verified_sources.json')
    assert sha(p)==src['sources']['tasks']['sha256'] and sha(HERE/'verified_policy.md')==src['sources']['policy']['sha256']
    d=Document(p.read_bytes()); out={}
    for a in d.array((0,len(d.raw))):
        m=d.fields(a[0]);t=str(d.scalar(m['id']))
        # The official file also carries evaluation criteria. Never decode any such fields.
        start,end=m['user_scenario'];s=json.loads(d.raw[start:end])
        init=m.get('initial_state');v=d.raw[init[0]:init[1]] if init else None
        out[t]={'scenario':H(normal(s)),'instruction_fields':signature(fields(s)),'init_present':v is not None and v!=b'null','init_raw_hash':sha256(v).hexdigest() if v else None}
    return out

READ={'get_user_details','get_reservation_details'}
WRITE={'book_reservation','cancel_reservation','send_certificate','update_reservation_baggages','update_reservation_flights','update_reservation_passengers'}
ALLOWED=READ|WRITE|{'calculate','get_flight_status','list_all_airports','search_direct_flight','search_onestop_flight','transfer_to_human_agents','stop'}
def source_facts(trace):
    vis=[];counts=Counter();funcs=Counter();seen_tools=set();wrote=False;anchors=set()
    seen_receipts=set();clean=True;dialogue=set();seen_call_ids=[]
    for i,r in enumerate(trace):
        role=r['role'];assert role in ('assistant','tool','user') and r['turn_idx']==i
        txt=r['content'] or '';calls=json.loads(r['tool_calls']) if r['tool_calls'] else []
        if role in ('assistant','user') and txt:dialogue.add(role)
        if role=='assistant' and txt and calls:counts['assistant_public_content_alongside_calls']+=1
        cc=[{'name':c['name'],'arguments':c['arguments']} for c in calls if c['name']!='stop']
        if txt or cc:
            view_txt=re.sub(r'<(think|thinking|reasoning)>.*?</\1>','',txt,flags=re.I|re.S)
            vis.append((role,view_txt,cc))
        if not calls:continue
        assert role=='assistant'
        for c in calls:
            assert c['requestor']=='assistant' and isinstance(c['arguments'],dict) and c['name'] in ALLOWED
            funcs[c['name']]+=1; seen_call_ids.append(c.get('id'))
        j=i+1
        while j<len(trace) and trace[j]['role']=='tool':j+=1
        replies=trace[i+1:j];seen_receipts.update(range(i+1,j))
        counts['all_calls']+=len(calls);counts['all_receipts']+=len(replies)
        if len(calls)==1 and calls[0]['name']=='stop' and not replies:
            counts['stop_no_receipt']+=1
        elif len(calls)==len(replies)==1:
            c=calls[0];content=replies[0]['content']
            if content:counts['single_aligned_calls']+=1
            else:clean=False;counts['empty_receipts']+=1
            if not wrote and c['name'] in READ and content:
                try:obj=json.loads(content)
                except ValueError:obj=None
                idkey='user_id' if c['name']=='get_user_details' else 'reservation_id'
                if isinstance(obj,dict) and obj.get(idkey) and obj[idkey]==c['arguments'].get(idkey):
                    anchors.add(H([c['name'],c['arguments'],obj]))
        elif len(calls)==len(replies)>1:
            # No dedicated tool_call_id / tool-name envelope on a receipt row.
            counts['parallel_unidentified_calls']+=len(calls);counts['parallel_blocks']+=1;clean=False
        else:
            counts['mismatch_blocks']+=1;counts['mismatch_calls']+=len(calls);clean=False
        if any(c['name'] in WRITE for c in calls):wrote=True
    orphan=len([i for i,r in enumerate(trace) if r['role']=='tool' and i not in seen_receipts])
    counts['orphan_receipts']+=orphan
    counts['call_rows_missing_id']+=sum(not x for x in seen_call_ids)
    counts['repeat_nonempty_call_id_occurrences']+=sum(v-1 for v in Counter(x for x in seen_call_ids if x).values())
    return {'visible_sha256':H(vis),'turns':len(trace),'last_role':trace[-1]['role'],'counts':dict(counts),'tools':dict(funcs),
            'strict_singleton_alignment':clean and not orphan and dialogue=={'assistant','user'},'has_dialogue':dialogue=={'assistant','user'},
            'prewrite_singleton_object_receipt_hashes':sorted(anchors)}

def choose(t,rows,k):
    by=defaultdict(list)
    for r in rows:by[r['model']].append(r)
    models=sorted(by)
    for m in by:by[m].sort(key=lambda r:H([t,k,'row',r['index']]))
    for qs in sorted(combinations(models,2),key=lambda x:H([t,k,'query_models',x])):
        allowed=sorted(set(models)-set(qs),key=lambda x:H([t,k,'support_model',x]))
        if len(allowed)<4:continue
        q=[by[m][0] for m in qs]
        s=[];used=set(r['visible_sha256'] for r in q)
        if len(used)!=2:continue
        for pos in range(max(map(lambda m:len(by[m]),allowed))):
            for m in allowed:
                if pos<len(by[m]):
                    r=by[m][pos]
                    if r['visible_sha256'] not in used and len(s)<k:
                        used.add(r['visible_sha256']);s.append(r)
        if len(s)!=k or len({r['model'] for r in s})<4:continue
        if k==4 and len({r['model'] for r in s})!=4:continue
        anchors=set.intersection(*(set(r['prewrite_singleton_object_receipt_hashes']) for r in s+q))
        return {'S':[(r['index'],r['model']) for r in s],'Q':[(r['index'],r['model']) for r in q],
                'all_selected_share_prewrite_object_receipt':bool(anchors),'shared_prewrite_hashes':sorted(anchors)}
    return None

def main(create=False):
    p=HERE/'source.parquet';reg=read(HERE/'register.json');assert sha(p)==reg['parquet_sha256'] and p.stat().st_size==6511475
    db=duckdb.connect()
    counts=dict(db.execute('select version,count(*) from read_parquet(?) group by version',[str(p)]).fetchall())
    rows=db.execute("select index,task_id,model,user_scenario,trace from read_parquet(?) where version='original' order by index",[str(p)]).fetchall()
    cat=defaultdict(list);scenarios=defaultdict(set);instructions={};allrows=[]; index=set()
    for idx,t,m,s,trace in rows:
        assert idx not in index;index.add(idx)
        s=normal(s);sh=H(s);scenarios[t].add(sh);instructions[t]=fields(s)
        rec=dict(index=idx,task=t,model=m,scenario_sha256=sh,**source_facts(trace))
        allrows.append(rec);cat[t].append(rec)
    assert all(len(q)==1 for q in scenarios.values())
    v8={r['task']:r for r in read(V8/'inventory.json')['tasks'] if r['domain']=='airline'}
    verified=release();legacy,_,meta=old_profile('airline');matches=match(legacy,instructions)
    profiles=[];lineages=Counter();tiers=Counter();objcounts=Counter()
    for t in sorted(cat,key=int):
        h=next(iter(scenarios[t]));ih=signature(instructions[t]);data=cat[t]
        assert t in verified and t in v8
        hits=matches.get(t,{})
        bits=set(instructions[t].get('known_info',[]))
        named=[who for who,(_,name) in legacy.items() if len({x for x in name if x.isalpha() and len(x)>=2})>=2 and {x for x in name if x.isalpha() and len(x)>=2}<=bits]
        aliases=sorted(hits);corrob=next(iter(hits)) if len(hits)==1 and set(named)==set(hits) and set(x for x in legacy[aliases[0]][1] if x.isalpha() and len(x)>=2)<=set(legacy[aliases[0]][0]) else None
        lineage='unique_phrase_and_synthetic_identity' if corrob else 'phrase_only' if len(hits)==1 else 'multiple_or_unresolved'
        lineages[lineage]+=1
        pools={}
        for tier,rr in [('observable',[r for r in data if r['has_dialogue']]),('strict_receipt',[r for r in data if r['strict_singleton_alignment']])]:
            for k in (4,8):
                key=tier+'_'+str(k)+'S2Q';c=choose(t,rr,k);pools[key]=c
                if c:tiers[key]+=1;objcounts[key]+=int(c['all_selected_share_prewrite_object_receipt'])
        profiles.append({'task':t,'original_records':len(data),'models':len({r['model'] for r in data}),'distinct_visible':len({r['visible_sha256'] for r in data}),'strict_tracks':sum(r['strict_singleton_alignment'] for r in data),
           'scenario_sha256':h,'normalized_instruction_sha256':ih,'verified_snapshot_whole_scenario_match':h==verified[t]['scenario'],
           'verified_snapshot_instruction_match':ih==verified[t]['instruction_fields'],'sierra_v101_instruction_match':ih==v8[t]['instruction_fields_sha256'],
           'verified_snapshot_has_nonnull_initial_state':verified[t]['init_present'],'verified_snapshot_init_hash':verified[t]['init_raw_hash'],
           'legacy_lineage':lineage,'unique_phrase_candidate_ids':aliases,'corroborated_old_task':corrob,'corroborated_used_stratum':GROUP.get(FULL('airline',corrob)) if corrob else None,'pools':pools})
    tally=Counter();mod=Counter();tools=Counter()
    for r in allrows:tally.update(r['counts']);tools.update(r['tools']);mod[r['model']]+=1
    summary={'dataset_rows_by_version':counts,'original_rows':len(allrows),'unique_index':len(index),'unique_visible_records':len({r['visible_sha256'] for r in allrows}),
       'tasks':len(cat),'models':dict(mod),'tracks_per_task':dict(Counter(len(v) for v in cat.values())),'all_roles_on_every_task':all(len({r['model'] for r in vv})==7 for vv in cat.values()),
       'same_scenario_hash_per_task':len(scenarios),'verified_snapshot_whole_scenario_matches':sum(r['verified_snapshot_whole_scenario_match'] for r in profiles),'verified_snapshot_instruction_matches':sum(r['verified_snapshot_instruction_match'] for r in profiles),
       'sierra_v101_instruction_matches':sum(r['sierra_v101_instruction_match'] for r in profiles),'nonnull_init_verified_comparator':sum(r['verified_snapshot_has_nonnull_initial_state'] for r in profiles),
       'original_bench_lineage':dict(lineages),'distinct_corroborated_legacy_tasks':len({r['corroborated_old_task'] for r in profiles if r['corroborated_old_task']}),
       'strict_alignment_rows':sum(r['strict_singleton_alignment'] for r in allrows),'call_receipt_counts':dict(tally),'tool_name_counts':dict(tools),'model_disjoint_pool_capacity_tasks':dict(tiers),
       'same_prewrite_object_also_shared_in_selected_pool':dict(objcounts),'actual_per_run_initial_db_hashes':0,'actual_per_run_policy_hashes':0,'unambiguously_new_scenario_families':0,'certified_identical_full_initial_state_pools':0,'source_sha256':sha(p),'duckdb_version':duckdb.__version__}
    for name,out in [('tracks.json',allrows),('pools.json',profiles),('summary.json',summary)]:save(name,out,create)
    print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main('--create' in sys.argv)
