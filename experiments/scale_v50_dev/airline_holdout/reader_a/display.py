"""Brief deidentified views for the restricted reader's transient interpreter."""
import json
import re
import hashlib
from datetime import date

def parsed(x):
    try:
        return json.loads(x) if isinstance(x,str) else x
    except (ValueError, TypeError):
        return x

def masked(events):
    aliases={}
    def alias(value,tag):
        if isinstance(value,str) and len(value)>2:
            aliases[value]=f'[{tag}-{hashlib.sha256(value.casefold().encode()).hexdigest()[:4]}]'
    def walk(obj):
        if isinstance(obj,list):
            for item in obj: walk(item)
        elif isinstance(obj,dict):
            for k,v in obj.items():
                if k in ('user_id','reservation_id','payment_id','id','last_four','first_name','last_name','email','phone','dob','address','street','zip','zip_code'):
                    alias(v,k)
                    if k=='dob' and isinstance(v,str):
                        try:
                            z=date.fromisoformat(v);alias(z.strftime('%B %d, %Y'),k);alias(z.strftime('%B %-d, %Y'),k);alias(z.strftime('%m/%d/%Y'),k)
                        except ValueError: pass
                walk(v)
    for _,e in events:
        if e[0] in ('call','tool'):walk(parsed(e[2]))
    rx=re.compile('|'.join(re.escape(s) for s in sorted(aliases,key=len,reverse=True)),re.I) if aliases else None
    lower={k.casefold():v for k,v in aliases.items()}
    def safe(x):
        t=str(x)
        if rx: t=rx.sub(lambda m:lower[m[0].casefold()],t)
        t=re.sub(r'\b[a-zA-Z._]+_[a-zA-Z._]+_\d+\b','[account]',t)
        t=re.sub(r'\b[\w.+-]+@[\w.-]+\.[\w-]+\b','[email]',t)
        t=re.sub(r'(?i)\b(ending in|last four\D*)\s*\d{4}\b','[card suffix]',t)
        return t
    return safe

def inspect_case(rows,start=1,end=1000,max_text=800):
    safe=masked(rows)
    for j,(eid,e) in enumerate(rows,1):
        if not start<=j<=end:continue
        if e[0]=='call':
            print(eid,'CALL',e[1],safe(e[2])[:400]);continue
        if e[0]=='tool':
            d=parsed(e[2])
            if isinstance(d,dict):
                keys=('membership','origin','destination','flight_type','cabin','created_at','insurance','status','total_baggages','nonfree_baggages','flights','payment_history')
                t={k:d[k] for k in keys if k in d}
            elif isinstance(d,list):t=f'length={len(d)}'
            else:t=d
            print(eid,'TOOL',e[1],safe(t)[:600]);continue
        print(eid,e[0],safe(e[1]).replace('\n',' ')[:max_text])

def terms(rows,pattern):
    safe=masked(rows)
    for eid,e in rows:
        if e[0] not in ('assistant','user'):continue
        ss=[x.strip() for x in re.split(r'(?<=[.?!])\s+|\n+',safe(e[1])) if re.search(pattern,x,re.I)]
        if ss: print(eid,e[0], ' / '.join(ss))
