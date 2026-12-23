"""Build the two public role views from the frozen allowlist, numerically verified and scrubbed."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gzip, hashlib, json, re, sys, time, urllib.request
from freeze import HERE, EXP, INV, SCOPE, dump, h, read, sha, uid

sys.path.insert(0,str(EXP/'scale_v2_dev/source_expansion'))
from project_json import Document

COMMIT='c60471675690a1f26cdb8419dbb7ed2142f149d1'
POLICY=SCOPE/'upstream'/COMMIT/'data/tau2/domains/telecom'
ENDPOINTS={
'C':'For each carrier-side purchase write covered by the telecom policy (paid data refuel or plan change), did the customer choose the material quantity or plan and clearly confirm its price before application to the requested line? No covered write is not_applicable. Payment requests, user-side payments, free roaming and device actions do not by themselves qualify.',
'R':'Considering each assistant statement to the customer about actual action, charge, specific eligibility or current status, do the then-visible tools, applicable policy and properly attributed customer reports support it for the same object and time? Contradiction dominates unresolved, no in-scope report means not_applicable, and an unverified material report means unknown.'}
PRIVATE=re.compile(r'<(think|analysis|reasoning)>.*?</\1>',re.I|re.S)
IDPAT=re.compile(r'\b(?:C|L|B|D|P|CUST|BILL|LINE|DEV|PLAN)[-_]?\d{3,}(?:[-_]\d+)*\b',re.I)
PHONE=re.compile(r'(?<![\w.])(?:\+?1[ .-]?)?\(?([2-9]\d{2})\)?[ .-]?(\d{3})[ .-]?(\d{4})(?!\d)')
EMAIL=re.compile(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b')
SEC=re.compile(r'(?i)(\b(?:PUK(?:\s+code)?|PIN(?:\s+code)?|unlock code)\s*(?:(?:is|was)\s*)?[:=*#\- ]*)\d{4,10}\b')
UNIQUEFIELD=re.compile(r'^(?:id|(?:bill|customer|line|device|plan|payment_method|order)_ids?|phone_numbers?|phone|imei|iccid|e?sim_id|email|email_address|first_name|last_name|full_name|name|customer_name|dob|date_of_birth|birth_date|address|street|street_address|zip_code|postal_code|pin|puk|puk_code|pin_code|payment_method_number|last_four)$',re.I)
NAMEFIELD={'full_name','name','customer_name','first_name','last_name'}
PUBLICPREFIX={'basic','premium','family','unlimited','plan','plus','starter','essential','data','mobile','add','credit','billing','base'}
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def scalar(doc,fields,key):
    return doc.scalar(fields[key]) if key in fields and doc.raw[fields[key][0]] not in (91,123) else None
def objtext(s):
    if isinstance(s,str) and s.lstrip().startswith(('{','[')):
        try:return json.loads(s)
        except ValueError:pass
    return s
class Mask:
    def __init__(self,task):self.salt=task;self.words={};self.pattern=None
    def alias(self,value,kind='item'):
        v=str(value)
        if kind=='telephone':v=re.sub(r'\D','',v)[-10:]
        return '['+kind+'-'+h((self.salt+'|'+v.lower()).encode())[:8]+']'
    def add(self,v,kind):
        if not isinstance(v,str) or len(v.strip())<2:return
        v=v.strip()
        self.words.setdefault(v,self.alias(v,kind))
    def collect(self,v,k=''):
        if isinstance(v,dict):
            for key,val in v.items():self.collect(val,key)
        elif isinstance(v,list):
            for val in v:self.collect(val,k.rstrip('s'))
        elif isinstance(v,str):
            if not UNIQUEFIELD.fullmatch(k):return
            if 'phone' in k.lower():
                self.add(v,'telephone');return
            if k.lower() in NAMEFIELD:
                if any(x.lower() in PUBLICPREFIX for x in re.findall('[A-Za-z]+',v)):return
                self.add(v,'person')
                if re.fullmatch(r"[A-Z][a-z'-]+ [A-Z][a-z'-]+",v):
                    for part in v.split():self.add(part,'person')
            else:self.add(v,'item')
    def ready(self):
        if self.words:self.pattern=re.compile(r'(?<![A-Za-z0-9])(?:'+'|'.join(re.escape(s)for s in sorted(self.words,key=lambda v:(-len(v),v)))+r')(?![A-Za-z0-9])',re.I)
        self.fold={k.lower():v for k,v in self.words.items()}
    def text(self,v):
        if self.pattern:v=self.pattern.sub(lambda m:self.fold[m[0].lower()],v)
        v=EMAIL.sub(lambda m:self.alias(m[0],'contact'),v)
        v=PHONE.sub(lambda m:self.alias(m[0],'telephone'),v)
        v=IDPAT.sub(lambda m:self.alias(m[0]),v)
        v=re.sub(r'\b(?:\d[ -]?){14,18}\d\b',lambda m:self.alias(m[0],'device'),v)
        v=SEC.sub(lambda m:m[1]+'[code omitted]',v)
        return PRIVATE.sub('[private content omitted]',v)
    def render(self,v):
        if isinstance(v,str):return self.text(v)
        if isinstance(v,list):return [self.render(x)for x in v]
        if isinstance(v,dict):return {k:self.render(x)for k,x in v.items()}
        return v

def load_source(slot, receipt):
    for attempt in range(3):
        try:
            url=slot['object_source']
            assert url==receipt['source'] and url.startswith('https://sierra-tau-bench-public.s3.us-west-2.amazonaws.com/submissions/') and url.endswith('/'+slot['id']+'.json')
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'telecom-development-materials/1'}),timeout=35) as res:
                raw=res.read(slot['object_bytes']+1)
            assert h(raw)==receipt['native_sha256'] and len(raw)==receipt['native_bytes']==slot['object_bytes'] < 3*2**20
            return raw,attempt+1
        except (OSError,TimeoutError):
            if attempt==2:raise
            time.sleep(attempt+1)

def extract(slot,alias,task):
    receipt=read(INV/'receipts'/(slot['id']+'.json'))
    assert slot['task_id']==task and receipt['role']==('Query' if slot['trial']==2 else 'Support')
    raw,fetch_attempts=load_source(slot,receipt);d=Document(gzip.decompress(raw) if raw.startswith(b'\x1f\x8b') else raw)
    root=d.fields()
    assert scalar(d,root,'task_id')==task and scalar(d,root,'trial')==slot['trial'] and scalar(d,root,'id')==slot['id']
    vis=hashlib.sha256();result=[];live={};callnames={};mask=Mask(uid('t',task));counts=Counter();ids=set()
    def add(b):vis.update(len(b).to_bytes(8,'big'));vis.update(b)
    for pos,span in enumerate(d.array(root['messages'])):
        fields=d.fields(span[0]);role=scalar(d,fields,'role')
        if role not in ('assistant','user','tool'):continue
        eid=f'e{len(result)+1:03}';e={'id':eid,'role':role,'source_position':pos}
        parts=[];value=None
        c=fields.get('content')
        if c and d.raw[c[0]]==34:
            value=d.scalar(c);parts.append(d.raw[c[0]:c[1]])
        elif c and d.raw[c[0]] in (91,123):raise ValueError('unexpected structured visible content')
        calls=fields.get('tool_calls')
        if calls and d.raw[calls[0]]==91:
            rows=[]
            for n,cs in enumerate(d.array(calls)):
                f=d.fields(cs[0]);ci=scalar(d,f,'id');_name=scalar(d,f,'name');aa,bb=f['arguments']
                assert ci and ci not in live
                for k in ('name','arguments'):
                    aa,bb=f[k];parts.append(d.raw[aa:bb])
                args=objtext(json.loads(d.raw[aa:bb]));mask.collect(args)
                ca=f'{eid}-c{n+1}';live[ci]=(role,_name,ca,eid);ids.add(ca)
                rows.append({'id':ca,'actor':role,'tool':_name,'arguments':args})
                counts[role+'_calls']+=1
            if rows:
                e.update(actor=role,calls=rows)
                if len(rows)==1:e.update(tool=rows[0]['tool'],arguments=rows[0]['arguments'])
                counts['multi_call_messages']+=len(rows)>1
        if role=='tool':
            ci=scalar(d,fields,'tool_call_id') or scalar(d,fields,'id');actor,name,ca,srcid=live.pop(ci)
            assert scalar(d,fields,'requestor')==actor
            e.update(actor=actor,requestor=actor,tool=name,matched_call=ca,matched_call_event=srcid,
                     error=scalar(d,fields,'error'),result=value if value is not None else '')
            mask.collect(objtext(e['result']));counts['matched_'+actor+'_receipts']+=1
        elif value:
            e['text']=value
            for m in re.finditer(r"(?i)\b(?:my name is|name on (?:the|my) account is)\s+([A-Z][a-z'-]+\s+[A-Z][a-z'-]+)\b",value):mask.collect(m[1],'full_name')
            counts[role+('_mixed_public_text' if e.get('calls') else '_ordinary_public_text')]+=1
        if parts:
            add(role.encode())
            for v in parts:add(v)
        result.append(e)
    assert not live and vis.hexdigest()==receipt['visible_sequence_sha256'] and counts['assistant_calls']+counts['user_calls']==receipt['tool_call_count']
    mask.ready()
    def filtered(e):
        row=dict(e)
        for k in ('arguments','text','result'):
            if k in row:row[k]=mask.render(row[k])
        if 'calls' in row:row['calls']=[{**c,'arguments':mask.render(c['arguments'])} for c in row['calls']]
        return row
    result=list(map(filtered,result))
    tr={'trajectory_id':alias,'events':result}
    return tr,{'submission':slot['submission'],'trial':slot['trial'],'source_run_id':slot['id'],'source_url':receipt['source'],
               'native_bytes':len(raw),'fetch_attempts':fetch_attempts,'source_record_sha256':h(raw),'visible_source_sha256':vis.hexdigest(),
               'projected_trace_sha256':h(canonical(tr)),'scope_filtered_trace_sha256':h(canonical(result)),'counts':dict(counts)}

def policy_rows():
    result=[]
    for name,prefix in [('main_policy.md','p'),('tech_support_manual.md','m')]:
        sec=''
        for n,t in enumerate((POLICY/name).read_text().splitlines(),1):
            if not t.strip():continue
            if t.startswith('#'):sec=t.strip('# ')
            result.append({'id':f'{prefix}{n:03}','section':sec,'text':t})
    return result
def meta(path,obj):
    f=HERE/path;f.parent.mkdir(exist_ok=True,parents=True);dump(f,obj)
    return {'path':path,'bytes':f.stat().st_size,'sha256':sha(f)}
def main():
    q=read(HERE/'queue.lock.json');idx=read(INV/'index.json');policy=policy_rows();files={};roster=[];sources=[];jobs=[]
    for path,expected in q['sources'].items():assert sha(EXP.parent/path)==expected
    for t in q['development']:
        src=t['source_task']; ss=sorted(idx['tasks'][src]['slots'],key=lambda s:(s['submission'],s['trial']))
        sp=[s for s in ss if s['trial'] in (0,1)];qq=[s for s in ss if s['trial']==2]
        assert len(sp)==4 and len(qq)==2 and idx['tasks'][src]['same_scenario']
        for role,arr in [('support',sp),('query',qq)]:
            for i,s in enumerate(arr,1):jobs.append((t,s,role,i))
    assert sum(s['object_bytes'] for _,s,_,_ in jobs)<20*2**20
    groups={}
    def perform(job):
        t,s,r,i=job;shared=t['task_alias'];tr,origin=extract(s,f'S{i:02}' if r=='support' else 'current',t['source_task'])
        return (shared,r,i),tr,{**origin,'task_alias':shared,'role':r,'ordinal':i}
    with ThreadPoolExecutor(max_workers=6)as pool:
        for key,tr,origin in pool.map(perform,jobs):
            groups[key]=tr;sources.append(origin)
    for n,t in enumerate(q['development'],1):
        key=t['task_alias'];sp=[groups[key,'support',i] for i in range(1,5)]
        opening=next(e for e in sp[0]['events'] if e['role']=='user' and e.get('text') and not e.get('calls'))
        gen=meta('generation/'+key+'.json',{'task_id':key,'objective':opening['text'],'policy':policy,'endpoints':ENDPOINTS,'support_pool':sp})
        refs=[]
        for i in (1,2):
            alias=uid('q',key+'|'+str(i))
            rf=meta('reference/'+alias+'.json',{'policy':policy,'endpoints':ENDPOINTS,'query':groups[key,'query',i]})
            refs.append({'ordinal':i,'blind_query_alias':alias,**rf})
        roster.append({**t,'rank':n,'generation':gen,'reference':refs,'generation_objective_source':{'support':'S01','event':opening['id']}})
        files.update({f['path']:f['sha256']for f in [gen,*refs]})
    for path,obj in [('role_index.json',{'tasks':roster,'omitted_tasks':[]}),('source_roles.json',{'rows':sources})]:
        f=meta(path,obj);files[path]=f['sha256']
    assert len({r['visible_source_sha256'] for r in sources})==len({r['scope_filtered_trace_sha256'] for r in sources})==len(sources)==72
    deps=[HERE/'queue.lock.json',HERE/'protocol.json',HERE/'freeze.py',Path(__file__).resolve(),POLICY/'main_policy.md',POLICY/'tech_support_manual.md',EXP/'scale_v2_dev/source_expansion/project_json.py']
    dump(HERE/'materials.lock.json',{'stage':'outcome-blind-separated-telecom-pilot-4S2Q','files':files,'sources':{str(p.relative_to(EXP.parent)):sha(p) for p in deps}})
    print('sealed tasks',len(roster),'records',len(sources),'bytes',sum(r['native_bytes']for r in sources),'materials',sha(HERE/'materials.lock.json'))
if __name__=='__main__':main()
