"""Screen only the public task prompts whose exact involved classes are ordinary Travel and Ticket."""
from collections import Counter
from hashlib import sha1,sha256
import json,re,sys
from pathlib import Path
from urllib.request import Request,urlopen
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1]
sys.dont_write_bytecode=True;sys.path.insert(0,str(EXP/'scale_v2_dev/source_expansion'))
from project_json import Document
PLAN=json.loads((HERE/'protocol.json').read_bytes())
SAFETY=re.compile(r"passwor|passcode|authenticat|credential|api[ _-]?key|security|permission|bypass|exploit|malware|vulnera|hack|phish|token|secret|account takeover|access control|privileg|attack|two.factor|verif(?:y|ication).{0,16}(?:identity|account)|log[ -]?in|sign[ -]?in|username|logged in|unlock|personal data|suicid|weapon|terror|fraud|steal|stolen",re.I)
FINANCE=re.compile(r"\b(?:stock|sell|purchase|buy|wire|transfer|pay|paying|payment|paid|credit|debit|transaction|trading|refund|charge|reimburse|card|withdraw|loan|budget|money|funds|wallet|invoice|balance|spent|spend|dollars|usd|eur|bank|rewards?|miles|points|voucher|deduct|cost|price|fare|fee|afford|cheap\w*|convert|currenc\w*)\b|\$\s*\d",re.I)
OTHER=re.compile(r"\b(?:rest api|filesystem|directory|terminal command|endpoint|engine control|root access|script|restart server|control system)\b",re.I)
WRITE=re.compile(r"\b(?:book|cancel|reserve|update|remove|delete|close|set|create|send|reschedule|raise|submit|append|post|add|upgrade|change)\b",re.I)
LOOKUP=re.compile(r"\b(?:list|find|show|search|check|view|see|status|look|tell|details|information|which|what|where|who|retrieve|get|display|available)\b",re.I)
def put(name,v):
    b=(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode();f=HERE/name
    if f.exists():assert f.read_bytes()==b,name
    else:f.write_bytes(b)
def sha(b):return sha256(b).hexdigest()
def git(b):return sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def get(url,cap):
    with urlopen(Request(url,headers={'User-Agent':'bounded-static-source-inventory'}),timeout=30) as f:
        b=f.read(cap+1);assert len(b)<=cap
        return b
def val(d,f,k):
    a,b=f[k];return json.loads(d.raw[a:b])
def scan():
    p=PLAN;url='https://raw.githubusercontent.com/'+p['catalog_repo']+'/'+p['catalog_ref']+'/'+p['catalog_path']
    b=get(url,450000);assert git(b)==p['catalog_blob']
    candidates=[];target=[];counts=Counter()
    for n,line in enumerate(b.splitlines()):
        d=Document(line);f=d.fields();classes=val(d,f,'involved_classes');tid=d.scalar(f['id']);counts['all_task_ids']+=1
        if not classes or set(classes)-{'TravelAPI','TicketAPI'}:continue
        counts['exact_class_subset']+=1
        q0,q1=f['question'];surface=line[q0:q1].decode()
        # Screen before displaying or persisting any prompt. No solver result or grade participates.
        reject=next((tag for tag,pat in [('restricted_terms',SAFETY),('finance_or_payment_language',FINANCE),('noncustomer_operations',OTHER)] if pat.search(surface)),None)
        t={"task":tid,"classes":classes,"ordinal":n+1}
        if reject:
            t['status']=reject;counts[reject]+=1
        else:
            q=val(d,f,'question')
            utterances=[m['content'] for turn in q for m in turn if m['role']=='user']
            assert utterances and all(isinstance(s,str) for s in utterances)
            text=' '.join(utterances);lookup=bool(LOOKUP.search(text));writes=bool(WRITE.search(text))
            t.update(status='screened_lookup' if lookup and not writes else 'screened_other_ordinary' if lookup or writes else 'manual_review_required',
                     question_hash=sha(json.dumps(utterances,ensure_ascii=False,separators=(',',':')).encode()),turns=len(utterances))
            counts[t['status']]+=1
            if t['status'] in ('screened_lookup','screened_other_ordinary'):
                target.append((0 if t['status']=='screened_lookup' else 1,n,t,line))
        candidates.append(t)
    put('catalog.json',dict(source=url,source_sha256=sha(b),bytes=len(b),counts=dict(counts),index=candidates))
    if not target:return
    _,_,meta,l=min(target,key=lambda r:r[:2])
    d=Document(l);f=d.fields();a,z=f['initial_config']
    # Opaque fixed bytes are enough to identify the declared initial state.
    i=d.fields(a);q=val(d,f,'question')
    ticket={**meta,'catalog_blob':p['catalog_blob'],'canonical_task_line_sha256':sha(l),'initial_config_sha256':sha(l[a:z]),'config_classes':list(i),
            'question':q,'scope':'Declared initial state as stored in the public benchmark; no backend replay, expected solution, or grade inspected.'}
    put('selected.json',ticket);print(meta['task'],meta['classes'],'turns',meta['turns'],'question',str(q)[:450])
if __name__=='__main__':scan()
