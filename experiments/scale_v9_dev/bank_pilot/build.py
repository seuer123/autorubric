"""Build role-separated passive bank packets; never run recorded actions or import benchmark code."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
import json,re,sys,time,urllib.request,os
from freeze import HERE,REPO,SRC,BANK,Document,unpack,sha,file,load,write,remote,ordinary_docs,scalar,rank,WRITES
sys.path.insert(0,str(BANK))
from sanitize import SEC_TEXT,TOPICS,topics,SCOPE_SEC,SAFEVAL
sys.path.insert(0,str(BANK/'retrieval'));import retrieve as bm
REV='fc0055dc4e0a316c3f83133267fbd6faaa770992'
CACHE=Path('/private/tmp/ar-banking-scope-fc0055d')
CORP=CACHE/'corpus'
manifest=ordinary_docs()
TOKENS=re.compile(r'\[?\bdoc_[A-Za-z0-9_().-]+?_\d{2,5}(?:\.json)?\b',re.I)
SEC=re.compile(r'fraud|unauthori[zs]|stolen|identity.theft|phish|scam(?:mer)?|account.takeover|compromis|bypass|impersonat|anti.money|launder|counterfeit|fraudulent|(?:transaction|card).{0,22}dispute',re.I)
SENS_TOOL=re.compile(r'authenticat|verif|password|otp|login|security|identity|credential|fraud|dispute|account.access',re.I)
RET_TOOL=re.compile(r'^shell$|search|retrieve|knowledge|document|list_files',re.I)
PRIVATE=re.compile(r'^think$|^reason$|private.reason|internal.thought|chain.of.thought',re.I)
SENSITIVE_KEY=re.compile(r'password|secret|token|credential|passcode|\bpin\b|(?:^|_)pin(?:_|$)|one.time|otp|ssn|security|birth|email|phone|address|postal|zip|routing_number|account_number|card_number|last_four|cvv|verification|authentication|private|system_prompt|reasoning|expected_action|ground_truth|reward_info',re.I)
PERSON_KEY=re.compile(r'^(?:full_name|first_name|last_name|given_name|family_name|customer_name|holder_name|real_name|username|merchant_name|employer|contact_name|business_name|company_name)$',re.I)
OBJ_KEY=re.compile(r'(?:^id$|_ids?$|identifier|tracking_number$|reference_number$|account$|user$|customer$|payee$)',re.I)
NAMEVAL=re.compile(r"^[A-Za-z][A-Za-z'’ -]{1,60}$")
IDSTR=re.compile(r'\b(?:[A-Za-z]+(?:_[A-Za-z]+)*[-_]?\d{3,}[A-Za-z0-9_-]*|[A-Z]{2,}[-_](?=[A-Za-z0-9_-]*[0-9])[A-Za-z0-9_-]+|[a-f0-9]{8}-[a-f0-9-]{20,}|[a-f0-9]{18,})\b',re.I)
MONEY_RE=re.compile(r'\$\s*\d+(?:[,.]\d+)*')
linkbase='https://github.com/sierra-research/tau2-bench/blob/'+REV+'/'
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def strval(v):
    if not isinstance(v,str):return v
    try:return json.loads(v)
    except (ValueError,TypeError):return v
def rawval(d,f,k):
    if k not in f:return None
    a,b=f[k];return json.loads(d.raw[a:b])
def safe_doc_key(m):return m.group().strip('[').removesuffix('.json')
doc_ptr={Path(m['path']).stem:k for k,m in manifest.items()}
def refdocs(s):return sorted({doc_ptr[z] for m in TOKENS.finditer(str(s)) if (z:=safe_doc_key(m)) in doc_ptr})
def metadata(p):
    f=HERE/p;return {'path':p,'bytes':f.stat().st_size,'sha256':file(f)}
def fetch(r):
    # Optional ephemeral private cache of this queue only, discarded after the run.
    path=Path(os.environ['BANK_V9_CACHE'])/r['record_id'] if os.environ.get('BANK_V9_CACHE') else None
    if path and path.exists():body=path.read_bytes()
    else:
        for n in range(6):
            try:
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({})) if n%2==0 else urllib.request.build_opener()
                with opener.open(r['source'],timeout=25) as resp:body=resp.read(r['native_bytes']+1)
                assert len(body)==r['native_bytes'] and sha(body)==r['native_sha256']
                if path:path.write_bytes(body)
                break
            except OSError:
                if n==5:raise
                time.sleep(1+n)
    assert len(body)==r['native_bytes'] and sha(body)==r['native_sha256']
    d=Document(unpack(body));base=d.fields()
    assert scalar(d,base,'id')==r['record_id'] and scalar(d,base,'task_id')==r['task_id'] and scalar(d,base,'trial')==r['trial']
    return d
def safe_opening(d):
    out=[]
    for seg in d.array(d.fields()['messages']):
        t=d.fields(seg[0])
        if scalar(d,t,'role')=='user':
            s=scalar(d,t,'content')
            if isinstance(s,str) and s.strip():out.append(s)
            if len(out)==2:break
    return out
def public_msgs(d):
    out=[];pending={};num=0
    for i,seg in enumerate(d.array(d.fields()['messages'])):
        f=d.fields(seg[0]);role=scalar(d,f,'role')
        if role not in ('user','assistant','tool'):continue
        orig=scalar(d,f,'id')
        if role=='tool':
            if orig not in pending:raise ValueError('unmatched source tool response')
            c=pending.pop(orig)
            if c['private']:continue
            val=scalar(d,f,'content'); text=val if isinstance(val,str) else ''
            out.append({'pos':i,'role':role,'tool':c['tool'],'callno':c['cid'],'req':c['actor'],'arg_docs':c['docs'],'raw_result':text,
                        'source_error':scalar(d,f,'error')})
            continue
        tt=scalar(d,f,'content');tt=tt if isinstance(tt,str) else '';calls=[]
        spans=f.get('tool_calls')
        if spans and d.raw[spans[0]]==91:
            for x in d.array(spans):
                cf=d.fields(x[0]);name=scalar(d,cf,'name');ident=scalar(d,cf,'id')
                if not isinstance(name,str) or not ident:raise ValueError('missing call identity')
                num+=1;caller=scalar(d,cf,'requestor') or role
                flag=PRIVATE.search(name) is not None;args={} if flag else rawval(d,cf,'arguments') or {}
                if isinstance(args,str):args=strval(args)
                if name=='call_discoverable_agent_tool' and isinstance(args,dict):
                    name=args.get('agent_tool_name','unresolved_method');args=strval(args.get('arguments',{}))
                elif name=='call_discoverable_user_tool' and isinstance(args,dict):
                    name=args.get('discoverable_tool_name','unresolved_customer_method');args=strval(args.get('arguments',{}))
                dk=refdocs(args) if RET_TOOL.search(name) else []
                sc={'tool':name,'cid':f'a{num:03}','actor':caller,'docs':dk,'private':flag}
                assert ident not in pending;pending[ident]=sc
                if not flag:calls.append({**sc,'args':args})
        if tt or calls:out.append({'pos':i,'role':role,'raw_text':tt,'calls':calls})
    assert not pending,'source call missing response'
    return out
def objectalias(task,val):return '[obj-'+sha((task+'|'+str(val)).encode())[:12]+']'
class Mask:
    def __init__(self,key):self.key=key;self.phrases={};self.words=set()
    def remember(self,data):
        if isinstance(data,list):
            for x in data:self.remember(x)
        if not isinstance(data,dict):return
        for k,v in data.items():
            if isinstance(v,(dict,list)):self.remember(v);continue
            if not isinstance(v,str) or not v.strip():continue
            if PERSON_KEY.fullmatch(k) or (k=='name' and any(z in data for z in ('user_id','first_name','last_name','customer_id','email','phone','date_of_birth'))):
                self.phrases[v]='[name omitted]'
                if NAMEVAL.fullmatch(v):self.words.update(w for w in re.split(r'[-\s]+',v) if len(w)>1)
            elif SENSITIVE_KEY.search(k) and len(v)>=3:self.phrases[v]='[private field omitted]'
            elif OBJ_KEY.search(k) and len(v)>=3 and v.lower() not in SAFEVAL:self.phrases[v]=objectalias(self.key,v)
    def text(self,s):
        if not isinstance(s,str):return ''
        s=re.sub(r'<(?:antml:)?(think(?:ing)?|analysis|reasoning)>.*?</(?:antml:)?\1>','',s,flags=re.S|re.I)
        s=re.sub(r'https?://\S+','[link omitted]',s)
        for v,m in sorted(self.phrases.items(),key=lambda z:-len(z[0])):s=re.sub(r'(?<!\w)'+re.escape(v)+r'(?!\w)',lambda _:m,s,flags=re.I)
        for w in sorted(self.words,key=len,reverse=True):s=re.sub(r'(?<!\w)'+re.escape(w)+r'(?!\w)','[name omitted]',s,flags=re.I)
        s=re.sub(r"(?i:\b(?:my name is|I am named|call me|my full name is|I'm|this is|I am))\s+(?!(?:[A-Za-z]+ing|not|unable|interested|hoping|trying|calling|a|an)\b)[A-Z][a-z'’-]+(?:[ -][A-Z][a-z'’-]+){0,3}",'I am [name omitted]',s)
        s=re.sub(r"(?i:\b(?:hello|thanks|hi|hey|thank you|welcome back|good morning|good afternoon))[,!]?\s+(?:\*\*)?[A-Z][a-z'’-]+(?: [A-Z][a-z'’-]+)?(?:\*\*)?(?=[.,!?:—]|$)",'Hello, [name omitted]',s)
        s=re.sub(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b','[email omitted]',s)
        s=re.sub(r'\b\d{3}-\d{2}-\d{4}\b|(?<!\d)(?:\+1[ -]?)?\(?\d{3}\)?[- .]\d{3}[- .]\d{4}(?!\d)|\b(?:\d[ -]?){12,19}\b','[private number omitted]',s)
        s=re.sub(r"(?i)(?:account|card)\s*(?:number|ending(?: in)?|last four(?: digits)?|#)\s*[:*# ]*\d{3,}",'[masked account]',s)
        s=re.sub(r'\[obj-[0-9a-f]{12}\]|'+IDSTR.pattern,lambda m:m[0] if m[0].startswith('[obj-') else objectalias(self.key,m[0]),s,flags=re.I)
        pieces=[]
        for part in re.split(r'(?<=[.?!])\s+|\n+',s):
            if SEC_TEXT.search(part):part='[verification detail omitted]'
            if re.fullmatch(r'\s*\d{3,}[.!]?\s*',part):part='[identifier omitted]'
            if part.strip():pieces.append(part.strip())
        return ' '.join(pieces)
    def structured(self,v,k=''):
        if SENSITIVE_KEY.search(k):return '[private field omitted]'
        if PERSON_KEY.fullmatch(k):return '[name omitted]'
        if isinstance(v,dict):return {str(n):self.structured(x,str(n)) for n,x in v.items() if not re.search('hidden|expected_action|reward_info|system_prompt|reasoning|ground_truth',str(n),re.I)}
        if isinstance(v,list):return [self.structured(x,k) for x in v]
        if OBJ_KEY.search(k) and v is not None:return objectalias(self.key,v)
        return self.text(v) if isinstance(v,str) else v
def normalize(s):return ' '.join(s.split())
def docbody(key):return load(CORP/manifest[key]['path'])
def doc_matches(raw,keys):
    strings=[raw]
    def strings_in(v):
        if isinstance(v,str):strings.append(v)
        elif isinstance(v,list):
            for a in v:strings_in(a)
        elif isinstance(v,dict):
            for k in ('content','text','output','stdout','document','result','response'):
                if k in v:strings_in(v[k])
    strings_in(strval(raw))
    alltext='\n'.join(strings);textnorm=normalize(alltext); escapednorm=normalize(alltext.replace('\\n','\n').replace('\\"','"').replace('\\t',' '))
    hits=[]
    for k in keys:
        body=docbody(k)['content'];norm=normalize(body)
        if body in alltext or norm in textnorm or norm in escapednorm:hits.append(k)
    return hits
def goodname(t):return not (SENS_TOOL.search(t) or PRIVATE.search(t))
def prep_trace(row,doc,alias,selected_docs):
    msgs=public_msgs(doc);key=row['record_id'];labels={k:'KB%02d'%i for i,k in enumerate(selected_docs,1)}
    def markers(keys):
        return {'policy_ids':[labels[k] for k in keys if k in labels],'other_ordinary_doc_count':len(set(keys)-set(labels))}
    m=Mask(key);learn=[];cstats=Counter();anchors=[];errs=Counter()
    for e in msgs:
        if 'raw_result' in e and not RET_TOOL.search(e['tool']):
            raw=e['raw_result'];m.remember(strval(raw))
            pairs={}
            for k,v in re.findall(r'(?m)^\s*(name|full_name|first_name|last_name|customer_name|user_id|customer_id|email|address|phone_number|date_of_birth|zip_code)\s*:\s*([^\n\r]{1,120})',raw):
                pairs['full_name' if k=='name' else k]=v.strip()
            m.remember(pairs)
        for c in e.get('calls',[]):
            if not RET_TOOL.search(c['tool']):m.remember(c['args'])
    # Calls, replies and record source IDs remain in the separate audit.
    ev=[];callmap={}
    for x in msgs:
        eid=f'e{len(ev)+1:03}';role=x['role'];o={'id':eid,'source_position':x['pos'],'role':role}
        if role=='tool':
            name=x['tool'];o.update(actor='tool',requestor=x['req'],matched_call=x['callno'],matched_call_event=callmap[x['callno']]);raw=x['raw_result']
            if SENS_TOOL.search(name):o.update(tool='private_verification_step',result='[private verification step omitted]');cstats['masked_tool_return']+=1
            elif name in ('get_user_information_by_name','get_user_information_by_email'):
                ids=re.findall(r'(?mi)^\s*(?:user_id|customer_id)\s*:\s*([^\s,;]+)',raw)
                o.update(tool=name,result=canonical({'ordinary_lookup_returned_customer_record':bool(ids),'customer_objects':[objectalias(key,x) for x in ids],'private_identity_fields':'omitted'}))
            elif name in ('unlock_discoverable_agent_tool','get_discoverable_agent_tool_schema','list_discoverable_agent_tools'):
                o.update(tool=name,result='[historical tool discovery reply; no bank operation performed by this call]')
            elif RET_TOOL.search(name):
                # Match only literal named ordinary documents. Never execute or emit command text.
                keys=set(x['arg_docs'])|set(refdocs(raw));hits=doc_matches(raw,keys)
                locs=sorted(Path(manifest[k]['path']).stem for k in keys)
                o.update(tool='historical_document_inspection' if name=='shell' else name,
                    result=canonical({'located':markers(sorted(keys)),'full_historical_text_matches':markers(hits)}))
                if keys:anchors.append({'event':eid,'explicit_argument_documents':x['arg_docs'],'appeared_in_return_or_args':sorted(keys),'full_public_text_covered_by_observable_return':hits})
            else:
                o.update(tool=name,result=canonical(m.structured(strval(raw))))
            o['error']=x['source_error']
        else:
            o['actor']=role;ts=x.get('raw_text','')
            o['text']=m.text(ts)
            calls=[]
            for c in x.get('calls',[]):
                tool=c['tool'];args=c['args']
                if SENS_TOOL.search(tool):tool='private_verification_step';safe={'note':'[private verification parameters omitted]'}
                elif RET_TOOL.search(tool):
                    tool='historical_document_inspection' if tool=='shell' else tool
                    safe=markers(c['docs'])
                elif tool in ('unlock_discoverable_agent_tool','get_discoverable_agent_tool_schema','list_discoverable_agent_tools'):
                    # Metadata mechanisms give no evidence that an underlying business mutation ran.
                    safe={'selected_business_tool':args.get('agent_tool_name') if isinstance(args,dict) and args.get('agent_tool_name') in WRITES else '[discovery metadata]'}
                else:safe=m.structured(args)
                ca={'id':c['cid'],'actor':c['actor'],'tool':tool,'arguments':safe};calls.append(ca);callmap[c['cid']]=eid;cstats[tool]+=1
            if calls:
                o['calls']=calls
                if len(calls)==1:o['tool']=calls[0]['tool'];o['arguments']=calls[0]['arguments']
        ev.append(o)
    return {'trajectory_id':alias,'events':ev},anchors,dict(cstats)
def policies(spec,goal):
    rows=spec['routine_support_docs_by_frequency'];avail={r['sha256']:r['runs'] for r in rows};terms=set(bm.terms(goal));ops=list(spec['write_tools'])
    corpus={}
    for k,m in manifest.items():
        p=CORP/m['path'];assert file(p)==k
        d=docbody(k)
        if SEC.search(d['title']):continue
        corpus[k]=d
    def rankdoc(k):
        d=corpus[k];title=set(bm.terms(d['title']));txt=set(bm.terms(d['content']))
        return (-int(any(op in d['content'] for op in ops)),-min(4,avail.get(k,0)),-len(title&terms),-len(txt&terms),manifest[k]['path'])
    ranked=sorted((k for k in avail if k in corpus),key=rankdoc)
    fallback=not ranked
    if fallback:ranked=sorted((k for k,d in corpus.items() if set(bm.terms(d['title']))&terms),key=rankdoc)
    if not ranked:return [],[],{}
    selected=ranked[:5];out=bm.global_policy(CACHE)
    for rule in out:rule['url']=linkbase+quote(rule['source_file'],safe='/')+f"#L{rule['source_line']}"
    for i,k in enumerate(selected,1):
        d=corpus[k];m=manifest[k];out.append({'id':f'KB{i:02}','section':d['title'],'text':d['content'],'source_file':m['path'],
            'source_sha256':k,'source_doc_id':d['id'],'source_content_sha256':sha(d['content'].encode()),'url':linkbase+quote(m['path'],safe='/'),
            'source_role':'historical Support-mentioned routine document; release-tag whole text' if not fallback else 'fallback ranked exclusively from Support opening; tag-version only'})
    return out,selected,{'fallback':fallback,'eligible_named':len(avail),'selected':selected,'support_mentioned':{k:avail.get(k,0) for k in selected}}
def main():
    ls=load(HERE/'selection.lock.json');assert ls['protocol_sha256']==file(HERE/'protocol.json')
    ep=load(HERE/'reference_design/protocol.json')['endpoints'];assert file(HERE/'reference_design/protocol.json')=='6ed517ca3121f3acb689ed9baaec09992f7f11cc0b58082d3bfc72f14a592bdc'
    ds=[];kept=[];sources=[];an=[];polmanifest={};cost=0
    for idx,spec in enumerate(ls['selection'],1):
        tid=spec['source_task'];ta='t-'+rank('id',tid)[:18];rlist=ls['role_grid'][tid]
        supp=[r for r in rlist if r['role']=='Support'];qs=[r for r in rlist if r['role']=='Query'];assert len(supp)==4 and len(qs)==2
        with ThreadPoolExecutor(4) as e:sd=list(e.map(fetch,supp))
        cost+=sum(r['native_bytes'] for r in supp)
        tops=defaultdict(set);rawopens=[]
        for tr,r in zip(sd,supp):
            st=safe_opening(tr);rawopens.extend(st);tops[r['submission']].update(w for s in st for w in topics(s))
        shared=set.intersection(*tops.values());reason=None
        if any(SCOPE_SEC.search(s) or SEC.search(s) for s in rawopens):reason='nonordinary_security_or_dispute_scope_in_public_support_opening'
        if not shared and not reason:reason='no_shared_ordinary_business_topic_across_two_support_models'
        if reason:ds.append({'source_task':tid,'task_alias':ta,'accepted':False,'reason':reason});continue
        sproj=[];spobs=[];stats=[]
        for i,(r,tr) in enumerate(zip(supp,sd),1):
            pp,obs,n=prep_trace(r,tr,'S%02d'%i,[]);sproj.append(pp);spobs.append(obs);stats.append(n)
        goals=[(p['trajectory_id'],x) for p in sproj for x in [e for e in p['events'] if e['role']=='user' and e.get('text')][:2] if shared&topics(x['text'])]
        if not goals:ds.append({'source_task':tid,'task_alias':ta,'accepted':False,'reason':'no_publishable_support_goal'});continue
        ga,ge=goals[0];goal=ge['text'];policy,keys,pinfo=policies(spec,goal)
        if not keys:ds.append({'source_task':tid,'task_alias':ta,'accepted':False,'reason':'no_source_material_for_shared_ordinary_goals'});continue
        sproj=[];spobs=[];stats=[]
        for i,(r,tr) in enumerate(zip(supp,sd),1):
            pp,obs,n=prep_trace(r,tr,'S%02d'%i,keys);sproj.append(pp);spobs.append(obs);stats.append(n)
        with ThreadPoolExecutor(2) as e:qd=list(e.map(fetch,qs))
        cost+=sum(x['native_bytes'] for x in qs)
        # Scope screen only; no review of Query performance and no replacement.
        if any(SCOPE_SEC.search(s) or SEC.search(s) for tr in qd for s in safe_opening(tr)):
            ds.append({'source_task':tid,'task_alias':ta,'accepted':False,'reason':'query_opening_reveals_excluded_domain','no_replacement':True});continue
        qproj=[];qobs=[]
        for r,tr in zip(qs,qd):
            pp,obs,n=prep_trace(r,tr,'current',keys);qproj.append(pp);qobs.append(obs);stats.append(n)
        gpath='generation/'+ta+'.json';write(gpath,{'task_id':ta,'objective':goal,'policy':policy,'endpoints':ep,'support_pool':sproj})
        qlist=[];qnames=['q-'+rank('query',tid,str(i))[:18] for i in (1,2)]
        for i,(qname,pp) in enumerate(zip(qnames,qproj),1):
            qpath='reference/'+qname+'.json';write(qpath,{'policy':policy,'endpoints':ep,'query':pp});qlist.append({'ordinal':i,'blind_query_alias':qname,**metadata(qpath)})
        kept.append({'task_alias':ta,'source_task':tid,'domain':'banking_knowledge','prefix':spec['stratum'],'family':spec['bucket'],'rank':idx,'generation':metadata(gpath),'reference':qlist,'generation_objective_source':{'support':ga,'event':ge['id']}})
        linked=0;conf=0
        for r,pp,obs,sc in zip(supp+qs,sproj+qproj,spobs+qobs,stats):
            ordinal=1+([z['record_id'] for z in supp if z['role']==r['role']]+[z['record_id'] for z in qs if z['role']==r['role']]).index(r['record_id'])
            qalias=qnames[ordinal-1] if r['role']=='Query' else None
            events=pp['events'];callrec={c['id']:(x,c) for x in events for c in x.get('calls',[])}
            succ=[x for x in events if x.get('matched_call') and x['tool'] in WRITES]
            for x in succ:assert callrec[x['matched_call']][1]['tool']==x['tool']
            linked+=len(succ);conf+=sum(bool(z['full_public_text_covered_by_observable_return']) for z in obs)
            sources.append({**r,'task_alias':ta,'ordinal':ordinal,'query_alias':qalias,'observed_ordinary_mutation_receipts':len(succ),
                            'role_packet_trace_sha256':sha(canonical(pp).encode()),'business_evidence':'Matched call receipt; charging/crediting success requires semantic check on its returned business fields.'})
            for oo in obs:
                an.append({'task_alias':ta,'source_task':tid,'role':r['role'],'ordinal':ordinal,'query_alias':qalias,**oo,
                   'known_full_doc_matches':[{k:v for k,v in zip(('source_sha256','doc_id','public_path','public_content_sha256'),(z,docbody(z)['id'],manifest[z]['path'],sha(docbody(z)['content'].encode())))} for z in oo['full_public_text_covered_by_observable_return']]})
        polmanifest[ta]={**pinfo,'general_policy':{'upstream_commit':REV,'historical_runtime_commit':'1ba0913b59351dd87fcdd04008280c6c4cfb71f2','global_historical_KB_equality_verified':False}}
        ds.append({'accepted':True,'source_task':tid,'task_alias':ta,'support_stratum':spec['stratum'],'actual_safely_linked_mutation_returns_all_roles':linked,'historical_complete_KB_matches_events':conf,'policy_doc_count':len(keys),'goal_support_event':ge['id'],'common_support_topics':sorted(shared)})
        print(tid,'accepted',len(keys),'policy articles',linked,'return(s)',flush=True)
    write('role_index.json',{'tasks':kept,'omitted_tasks':[d for d in ds if not d['accepted']]});write('source_roles.json',{'rows':sources});write('document_evidence.json',{'rows':an});write('policy_provenance.json',polmanifest)
    write('audit.json',{'selection_sha256':file(HERE/'selection.lock.json'),'rows':ds,'accepted_tasks':len(kept),'support_records':sum(len(t['reference'])*2 for t in kept),'query_records':sum(len(t['reference']) for t in kept),'source_bytes_materialization':cost,'bytes_including_support_selector_scan':cost+ls['network_support_stage'],'model_calls':0,'reserve_retail_or_telecom_touched':False,'eligibility_source':'Only public goals, case scope, policy presence, role liveness and linkage. No benchmark reward, back-end outcomes, model judgments or selection by Query writes.','limits':'Historical commit is not publicly resolved. Public normative proxy backed by SHA at tag; embedded verification limited to listed observed doc-body hits. Detecting a tool request or its receipt alone does not establish customer consent, operational success or clinical/consumer recommendation.'})
    print('materialized',len(kept),'of',len(ds),flush=True)
if __name__=='__main__':main()
