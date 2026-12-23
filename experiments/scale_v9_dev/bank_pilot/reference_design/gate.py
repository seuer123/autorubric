"""Query-only independent material and historical KB coverage validation; no model access."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path
import gzip,json,re,sys,time,urllib.request
from source_scope import BASE,HERE,EXP,OLD,REPO,read,dump,sha,h
from match_documents import corpus,match
from bank_intake import inventory,scope_tool
sys.path.insert(0,str(OLD/'source_expansion'))
from project_json import Document
PILOT=HERE.parent
OUT=PILOT/'reference_study'
D=re.compile(r'document|historical_document_inspection|knowledge|search_|kb_',re.I)
CAP=65000
def source_bytes(row):
    p=PILOT/'cache-location.tmp'
    raw=None
    if p.exists():
        f=Path(p.read_text().strip())/row['record_id']
        if f.is_file():raw=f.read_bytes()
    offline=raw is not None
    if raw is None:
        url=row['source'];assert url.startswith('https://sierra-tau-bench-public.s3.us-west-2.amazonaws.com/submissions/')and url.endswith('/'+row['record_id']+'.json')
        for i in range(3):
            try:
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))if i%2==0 else urllib.request.build_opener()
                with opener.open(url,timeout=30)as f:raw=f.read(row['native_bytes']+1)
                break
            except OSError:
                if i==2:raise
                time.sleep(1+i)
    assert raw is not None and len(raw)==row['native_bytes']<5*2**20 and h(raw)==row['native_sha256']
    return raw,offline
def simple(doc,fields,key):
    x=fields.get(key);return doc.scalar(x)if x and doc.raw[x[0]]not in (91,123) else None
def revisit(row,src,docs):
    raw,offline=source_bytes(row);blob=gzip.decompress(raw)if raw.startswith(b'\x1f\x8b')else raw;d=Document(blob);root=d.fields()
    assert simple(d,root,'id')==row['record_id'] and simple(d,root,'task_id')==row['task_id'] and simple(d,root,'trial')==row['trial']==2
    ev=src['query']['events'];es={e['source_position']:e for e in ev};ei={e['id']:e for e in ev};known={};trusted=[];locator=[];allcalls={};num=Counter();native_calls={}
    for pos,span in enumerate(d.array(root['messages'])):
        if pos not in es:continue
        e=es[pos];f=d.fields(span[0]);role=simple(d,f,'role')
        assert role==e['role']
        if role!='tool':
            if e.get('text'):
                assert isinstance(simple(d,f,'content'),str)and bool(simple(d,f,'content').strip())
                num[role+'_public_text']+=1
            native=[]
            spans=f.get('tool_calls')
            if spans and d.raw[spans[0]]==91:
                for cs in d.array(spans):
                    cf=d.fields(cs[0]);tool=simple(d,cf,'name')
                    if re.search(r'^think$|^reason$|private.reason|internal.thought|chain.of.thought',tool,re.I):continue
                    native.append((simple(d,cf,'id'),simple(d,cf,'requestor')or role))
            for c,(original_id,caller) in zip(e.get('calls',[]),native,strict=True):
                assert c['actor'] in ('assistant','user') and c['actor']==caller and c['id']not in allcalls
                allcalls[c['id']]=(e['id'],c['actor'],c['tool'])
                assert original_id not in native_calls;native_calls[original_id]=c['id']
            continue
        assert native_calls.pop(simple(d,f,'id'))==e['matched_call']
        assert simple(d,f,'requestor') in (None,e['requestor'])
        call,actor,op=allcalls.pop(e['matched_call']);assert (call,actor,op)==(e['matched_call_event'],e['requestor'],e['tool'])
        current=simple(d,f,'content');assert simple(d,f,'error')==e['error']
        if not isinstance(current,str):raise ValueError('Missing native tool content')
        num[actor+'_receipts']+=1;num['error_receipts']+=bool(e['error'])
        if D.search(e['tool']):
            args=ei[call];loc=' '.join(v for c in args.get('calls',[])if c['id']==e['matched_call'] for v in c.get('arguments',{}).get('ordinary_document_ids',[]))
            res=match(current,loc,docs)
            prior=[v['id']for v in res['full']]
            projected=json.loads(e['result'])
            for found in res['full']:
                trusted.append({'event':e['id'],**found});known.setdefault(found['id'],e['id'])
            for x in res['locator_only']:locator.append((e['id'],x))
            num['projected_only_full_examples']+=len(set(projected.get('complete_public_doc_matches',[]))-set(prior))
            num['independent_only_full_examples']+=len(set(prior)-set(projected.get('complete_public_doc_matches',[])))
    assert not allcalls and not native_calls
    checks={'confirmed_full_article_events':trusted,'known_historical_first_event':known,'distinct_locator_only':sorted({s for e,s in locator}),
            'source_sha256':row['native_sha256'],'native_bytes':len(raw),'used_already_cached_native':offline,'counts':dict(num)}
    return checks
def make():
    mats=PILOT/'materials.lock.json';assert mats.is_file(),'wait for pilot release'
    design=read(HERE/'design.lock.json')
    for p,d in design['files'].items():assert sha(REPO/p)==d
    policy=read(HERE/'protocol.json')['endpoints'];catalog=corpus();srcs=read(PILOT/'source_roles.json')['rows'];jobs=[]
    roster=read(PILOT/'role_index.json')['tasks']
    for t in roster:
        for s in t['reference']:
            raw=PILOT/s['path'];assert sha(raw)==s['sha256'];data=read(raw)
            assert set(data)=={'endpoints','policy','query'}and data['endpoints']==policy and data['query']['trajectory_id']=='current'
            origin=next(r for r in srcs if r['role']=='Query' and r['query_alias']==s['blind_query_alias'])
            assert origin['task_alias']==t['task_alias']
            jobs.append((t['task_alias'],s['blind_query_alias'],s['path'],data,origin))
    cached=HERE/'historical_article_matches.json'
    if not cached.exists():
        with ThreadPoolExecutor(max_workers=4)as pool:
            out=list(pool.map(lambda j:revisit(j[4],j[3],catalog),jobs))
        dump(cached,{'scope':'Complete authorized historical observations matched against whole ordinary release articles; independently linked Query messages only. No raw document shells, hidden goals, or identifying values retained.','rows':[{'task':j[0],'query':j[1],**v}for j,v in zip(jobs,out)]})
    hist={r['query']:r for r in read(cached)['rows']}
    rows=[];allops=Counter();filemap={};useful=False
    for ta,q,path,packet,source in jobs:
        ev=packet['query']['events'];inventory_ids=inventory(ev);info=hist[q];ident=set(info['known_historical_first_event']); pids={p['source_doc_id']for p in packet['policy']if p.get('source_doc_id')}; policychecks={}
        for p in packet['policy']:
            ap=p.get('source_file');assert ap
            base=(BASE/'corpus'/ap)if p.get('source_doc_id') else (BASE/ap)
            assert sha(base)==p['source_sha256']
            if p.get('source_doc_id'):assert read(base)['content']==p['text']
            policychecks[p['id']]='historical_query_whole_article'if p.get('source_doc_id') in ident else'release_proxy'
        calls={c['id']:(e,c)for e in ev if e['role']=='assistant'for c in e.get('calls',[])if c['actor']=='assistant'}
        receivers={e['matched_call']:e for e in ev if e['role']=='tool' and e['requestor']=='assistant'}
        mutations=[];unknown=[];read_count=0
        for cid,(e,c) in calls.items():
            assert cid in receivers
            ret=receivers[cid];op=c['tool'];kind=scope_tool(op);allops[op]+=1
            if kind!='out':(mutations if kind=='business_write'else unknown).append({'event':e['id'],'operation':op,'matched_call':cid,'return':ret['id'],'error':ret['error']})
            if kind=='out' and not D.search(op) and op not in ('private_verification_step',) and not any(s in op for s in ('discoverable','unlocked')):read_count+=1
        words=len(inventory_ids['R']);has=bool(words and (mutations or read_count or ident));useful=useful or has
        rows.append({'task':ta,'query':q,'path':path,'source_sha256':source['native_sha256'],'projection_sha256':sha(PILOT/path),'review_ids':inventory_ids,'current_policy':policychecks,
                     'read_business_return_candidates':read_count,'possible_business_writes':mutations,'unclassified_agent_operations':unknown,'query_bound_full_articles':len(ident),'n_common_articles':len(pids),'n_common_full_historical':len(ident&pids),'policy_global_exact':False,'has_possible_R_evidence':has})
    gate={'design':sha(HERE/'design.lock.json'),'source_materials':sha(mats),'tasks':len(roster),'queries':len(rows),'admission':'run-two-source-reads'if useful else'no-eligible-source-evidence',
          'basis':'At least one complete authorized ordinary Query has attributed public assistant text and a business action/return, read-state return or fully matched historical source. All admitted Query positions retained. A matching article still needs a specifically applicable rule; it does not establish bank consent automatically.',
          'source_tool_counts':dict(allops),'rows':rows}
    dump(HERE/'admission.json',gate)
    print(gate['admission'],len(roster),len(rows),'write Q',sum(bool(r['possible_business_writes'])for r in rows),'full docs Q',sum(bool(r['query_bound_full_articles'])for r in rows),flush=True)
    return gate
if __name__=='__main__':make()
