"""Stream the twelve fixed trial-0 Support objects; project actor, typed receipt and sparse nonidentifying anchors."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import ast
import gzip
import io
import json
import re
import sys
import urllib.request
from family_audit import HERE,INV,h,read,dump
sys.path.insert(0,str(HERE.parents[1]/'scale_v2_dev/source_expansion'))
from project_json import Document
COMMIT='c60471675690a1f26cdb8419dbb7ed2142f149d1'
SRC=HERE/'upstream'/COMMIT/'src/tau2/domains/telecom'
FAMILY_WORDS={
 'paid':r'\b(?:has been paid|bill (?:is|was) paid|payment (?:was |has been )?(?:made|received|successful|completed)|[Ii] (?:have |just )?paid)\b',
 'payment_request':r'\b(?:payment request|request for payment)\b',
 'status_paid':r'\b(?:paid|overdue|awaiting payment)\b',
 'choice_or_price':r'\b(?:per GB|price|cost|charge|refuel|add(?:ing)? (?:[0-9.]+|more) GB)\b',
 'explicit_yes':r'^\s*(?:yes\b|I confirm\b|go ahead\b|please proceed\b)',
 'administrative_completion':r'\b(?:I(?: have|\x27ve) (?:enabled|added|reactivated|resumed|sent|restored)|has been (?:enabled|added|reactivated|resumed|sent|restored)|(?:is|was) now (?:active|enabled))\b',
 'device_problem_resolved_wording':r"\b(?:working (?:now|again)|works now|issue (?:is|was) resolved|can (?:now )?send MMS|back (?:on|online)|(?:now |fully )?restored)\b",
 'device_problem_persists_wording':r"\b(?:still (?:not|can.t|cannot|unable)|no service|not working|not connected|can.t send|cannot send)\b",
 'reported_device_test':r'\b(?:speed test|test message|test SMS|test MMS|sent successfully|mms status|connected to)\b',
 'ask_to_verify':r'\b(?:let me know|please (?:try|check|confirm|test)|could you (?:try|check|confirm|test)|are you able|can you (?:try|check|confirm|test))\b',
 'phone_or_line':r'\b(?:line|phone number|device)\b',
 'roaming':r'\broaming\b','mms':r'\bMMS\b','mobile_data':r'\bmobile data\b'}
PRICE=re.compile(r'\$\s*\d{1,5}(?:\.\d{1,2})?(?!\d)|\b\d{1,2}(?:\.\d+)?\s*GB\b',re.I)
STATES={'active','suspended','closed','pending activation','enabled','disabled','overdue','paid','issued','awaiting payment','awaiting_payment','draft','disputed','pending verification'}
def declarations():
    result={}
    for actor,name in [('assistant','tools.py'),('user','user_tools.py')]:
        tree=ast.parse((SRC/name).read_text())
        for f in ast.walk(tree):
            if not isinstance(f,ast.FunctionDef):continue
            for a in f.decorator_list:
                if isinstance(a,ast.Call) and getattr(a.func,'id',None)=='is_tool' and len(a.args)==1:
                    result[actor,f.name]={'kind':getattr(a.args[0],'attr','UNKNOWN'),'line':f.lineno,'file':name}
    return result
def dig(t):return h(str(t).encode())[:16]
def safe_scalar(d,f,k):
    return d.scalar(f[k]) if k in f and d.raw[f[k][0]] not in (91,123) else None
def json_text(d,span):
    content=d.scalar(span) if d.raw[span[0]]==34 else None
    return content if isinstance(content,str) else None
def snippets(text):
    out={}
    for label,pattern in FAMILY_WORDS.items():
        m=re.search(pattern,text,re.I)
        if m:out[label]=m.group().strip()[:34]
    return out
def values(obj):
    out=[];ids=[];prices=[]
    def collect(v,p=''):
        if isinstance(v,dict):
            for k,x in v.items():
                k=str(k)
                if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,39}',k):continue
                path=(p+'.' if p else '')+k
                if k in ('status','state') and isinstance(x,str) and x.lower() in STATES:out.append({'path':path,'value':x.lower()})
                if k in ('line_id','bill_id','customer_id','plan_id') and isinstance(x,(int,str)):ids.append({'field':k,'hash':dig(str(x))})
                if k in ('gb_amount','amount_gb','refuel_gb','amount','total_due','price_per_gb','data_refuel_gb','refuel_amount','data_usage_gb','data_refueling_gb','roaming_enabled') and isinstance(x,(bool,int,float)):
                    prices.append({'path':path,'value':x})
                if isinstance(x,(dict,list)):collect(x,path)
        elif isinstance(v,list):
            for i,x in enumerate(v):collect(x,p+'['+str(i)+']')
    collect(obj);return {'states':out,'entities':ids,'numeric_fields':prices}
def project(slot,tools):
    assert slot['trial']==0 and slot['native_bytes']<3*2**20
    src=slot['url'];check=read(INV/'receipts'/(slot['id']+'.json'));assert check['role']=='Support' and check['source']==src
    assert src.startswith('https://sierra-tau-bench-public.s3.us-west-2.amazonaws.com/submissions/') and src.endswith('/'+slot['id']+'.json')
    with urllib.request.urlopen(urllib.request.Request(src,headers={'User-Agent':'telecom-scope-audit/1'}),timeout=25)as r:raw=r.read(slot['native_bytes']+1)
    assert len(raw)==slot['native_bytes'] and h(raw)==slot['native_sha256']==check['native_sha256']
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw))as f:body=f.read(3*2**20+1)
    else:body=raw
    assert len(body)<=3*2**20
    d=Document(body);top=d.fields()
    assert safe_scalar(d,top,'task_id')==slot['task_id'] and safe_scalar(d,top,'id')==slot['id'] and safe_scalar(d,top,'trial')==0
    out=[];live=defaultdict(list);metakeys=defaultdict(set);ct=Counter()
    for ordn,span in enumerate(d.array(top['messages'])):
        f=d.fields(span[0]);role=safe_scalar(d,f,'role')
        if role not in ('assistant','user','tool'):continue
        metakeys[role].update(f)
        public=json_text(d,f['content']) if 'content' in f else None
        signals=snippets(public) if public else {}
        calls=f.get('tool_calls');linked=[]
        if calls and d.raw[calls[0]]==91:
            for k,call in enumerate(d.array(calls)):
                props=d.fields(call[0]);op=safe_scalar(d,props,'name');cid=safe_scalar(d,props,'id');meta=tools.get((role,op))
                args={}
                if 'arguments'in props:
                    a,b=props['arguments'];v=json.loads(d.raw[a:b])
                    if isinstance(v,str):
                        try:v=json.loads(v)
                        except ValueError:v={}
                    if isinstance(v,dict):args=values(v)
                event=f'm{ordn}:c{k}'
                linked.append({'event':event,'actor':role,'tool':op,'definition':meta,'arguments_summary':args})
                if cid:live[cid].append((event,role,op))
                ct[role+'_calls']+=1;ct[role+'_'+(meta['kind'] if meta else 'UNKNOWN')]+=1
        if role=='tool':
            cid=safe_scalar(d,f,'tool_call_id') or safe_scalar(d,f,'id');prior=live.get(cid,[]);pair=prior.pop(0) if len(prior)==1 else None
            req=safe_scalar(d,f,'requestor');error=safe_scalar(d,f,'error')
            origin_ok=bool(pair and (req is None or pair[1]==req));name=pair[2] if pair else None
            classification='dispatcher_error' if error is True else 'returned_no_dispatcher_error' if error is False else 'returned_error_flag_absent'
            if public and re.match(r'^\s*(?:error\b|failure\b|failed\b|exception\b)',public,re.I):classification+=':text_error'
            decoded={}
            if public and public.lstrip().startswith(('{','[')):
                try:decoded=json.loads(public)
                except ValueError:pass
            ct['tool_receipts']+=1;ct['linked_receipts']+=origin_ok;ct[classification]+=1
            out.append(dict(position=ordn,role='tool',actor=pair[1] if pair else None,tool=name,requestor=req,
                            matched_call=pair[0] if origin_ok else None,receipt_kind=classification,content_sha256=h((public or '').encode()),
                            public_terms=signals,explicit_unit_expressions=PRICE.findall(public or '')[:8],**values(decoded)))
        else:
            ct[role+'_public_speech']+=bool(public and not linked)
            out.append(dict(position=ordn,role=role,public_speech=bool(public and not linked),speech_and_calls=bool(public and linked),
                            content_sha256=h((public or '').encode()),public_terms=signals,explicit_unit_expressions=PRICE.findall(public or '')[:8],
                            calls=linked))
    return {'record_id':slot['id'],'task_sha256':slot['task_sha256'],'prefix':slot['prefix'],'submission':slot['submission'],
            'trial':0,'support_receipt_hash':slot['receipt_sha256'],'native_sha256':slot['native_sha256'],'source_url':src,'source_bytes':len(raw),
            'counts':dict(ct),'message_field_names':{k:sorted(v) for k,v in metakeys.items()},'events':out}
def main():
    slots=read(HERE/'support_plan.json')['rows'];assert len(slots)==12;defs=declarations()
    rows=[None]*len(slots);needed=[(i,s)for i,s in enumerate(slots)if not (HERE/'support_anchors'/(s['id']+'.json')).is_file()]
    with ThreadPoolExecutor(max_workers=4)as ex:
        for (i,s),v in zip(needed,ex.map(lambda x:project(x[1],defs),needed)):
            dump(HERE/'support_anchors'/(s['id']+'.json'),v)
    for i,s in enumerate(slots):
        r=read(HERE/'support_anchors'/(s['id']+'.json'));assert (r['trial'],r['record_id'],r['native_sha256'])==(0,s['id'],s['native_sha256'])
        rows[i]=r
    counts=Counter();by=defaultdict(Counter);ops=defaultdict(Counter)
    for r in rows:
        counts.update(r['counts']);by[r['prefix']].update(r['counts'])
        for e in r['events']:
            for c in e.get('calls',[]):ops[c['actor']][c['tool']]+=1
    dump(HERE/'support_overview.json',{'records':len(rows),'distinct_tasks':len({r['task_sha256']for r in rows}),
        'raw_support_bytes':sum(s['native_bytes']for s in slots),'counts':dict(counts),'by_prefix':{k:dict(v)for k,v in by.items()},
        'observable_calls_by_actor':{k:dict(v)for k,v in ops.items()},
        'anchor_sha256':{s['id']:h((HERE/'support_anchors'/(s['id']+'.json')).read_bytes()) for s in slots},
        'interpretation':'Dispatcher no-error is a transport/tool-return property, not proof the user experienced resolution. Lexical signals are manually checkable pointers, never endpoint labels. Role and requestor are checked against the open call and decorated public tool owner. No future Query or hidden reward accessed.'})
    print('Verified',len(rows),'Support-only records;',counts)
if __name__=='__main__':
    (HERE/'support_anchors').mkdir(exist_ok=True);main()
