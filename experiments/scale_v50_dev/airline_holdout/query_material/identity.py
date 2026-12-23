"""Pseudonymize already-visible fields within a role; share token identity per task across roles."""
import hashlib
import json
import re
from collections import Counter

FIELDS={
 'user_id':'user','first_name':'given','last_name':'surname','surname':'surname','reservation_id':'reservation',
 'reservations':'reservation','reservation_ids':'reservation','booking_reference':'reservation','email':'email','email_address':'email',
 'street_address':'street','address1':'street','address2':'street','postal_code':'postal','zip':'postal',
 'phone':'phone','phone_number':'phone','address_line1':'street','address_line2':'street','passport_number':'passport',
 'passenger_id':'passenger','payment_id':'payment','payment_method_id':'payment','last_four':'ending',
 'last_four_digits':'ending','date_of_birth':'birthdate','dob':'birthdate','birthdate':'birthdate'
}
PM=re.compile(r'(?i)\b(credit_card|gift_card|travel_certificate|certificate|paypal|debit_card)_([A-Za-z0-9-]+)\b')
UID=re.compile(r'(?i)\b([a-z]+)_([a-z]+)_\d+\b')
MAIL=re.compile(r'(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b')
PHONE=re.compile(r'(?<!\w)(?:\+1[ -]?)?\(\d{3}\)[ -]?\d{3}[- ]\d{4}\b')
CARD=re.compile(r'(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)')
END=re.compile(r'(?i)(\b(?:ending(?:\s+(?:in|with))?|last\s+(?:four|4)(?:\s+digits)?(?:\s+(?:are|of))?)\s*[:#]?\s*)(\d{4})\b')
DOB=re.compile(r'(?i)(\b(?:DOB|date of birth|birthdate|born(?:\s+on)?)\s*(?:is|was|:)?\s*)(\d{4}-\d{2}-\d{2})\b')
def packed(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
def structured(v):
    if isinstance(v,str) and v.lstrip().startswith(('{','[')):
        try:return json.loads(v)
        except (TypeError,ValueError):pass
    return v
def aliases(task,events):
    tokens={};counts=Counter()
    def tok(v,kind):
        key=v.casefold()
        base=PM.fullmatch(v)
        if base:kind=base.group(1).lower()
        elif UID.fullmatch(v):kind='user'
        return '['+kind+'-'+hashlib.sha256(('v50|'+task+'|'+kind+'|'+key).encode()).hexdigest()[:10]+']'
    def add(v,kind):
        if isinstance(v,str) and v.strip() and kind not in ('ending','birthdate'):
            if kind=='payment' and not (PM.fullmatch(v) or re.search(r'\d',v)):return
            tokens[v.casefold()]=kind
    def collect(v,key=''):
        if isinstance(v,dict):
            for k,a in v.items():collect(k);collect(a,k)
        elif isinstance(v,list):
            for a in v:collect(a,key)
        elif isinstance(v,str):
            k=FIELDS.get(key)
            if k:add(v,k)
            for exp,kind in [(PM,'payment'),(UID,'user'),(MAIL,'email'),(PHONE,'phone')]:
                for m in exp.finditer(v):add(m.group(),kind)
    for event in events:
        if event[0]=='call':collect(event[2])
        elif event[0]=='tool':collect(structured(event[2]))
        else:collect(event[1])
    span=re.compile(r'(?<!\w)(?:'+'|'.join(re.escape(x) for x in sorted(tokens,key=lambda x:(-len(x),x)))+r')(?!\w)',re.I) if tokens else None
    def text(s):
        if span:s=span.sub(lambda m:tok(m[0],tokens[m[0].casefold()]),s)
        s=END.sub(lambda m:m[1]+tok(m[2],'ending'),s)
        s=DOB.sub(lambda m:m[1]+tok(m[2],'birthdate'),s)
        return CARD.sub(lambda m:tok(re.sub(r'\D','',m[0]),'long_number'),s)
    def render(v,k=''):
        if isinstance(v,(str,int)) and not isinstance(v,bool) and FIELDS.get(k) in ('ending','birthdate'):
            return tok(str(v),FIELDS[k])
        if isinstance(v,dict):return {text(a):render(b,a) for a,b in v.items()}
        if isinstance(v,list):return [render(b,k) for b in v]
        return text(v) if isinstance(v,str) else v
    new=[]
    for e in events:
        role=e[0]
        if role=='tool':
            ob=structured(e[2])
            if ob is not e[2] and isinstance(e[2],str):
                value=render(ob)
                content=packed(value) if value!=ob else e[2]
            else:content=render(e[2])
            new.append([role,e[1],content,e[3]])
        elif role=='call':new.append([role,e[1],render(e[2])])
        else:new.append([role,text(e[1])])
    for k in tokens.values():counts[k]+=1
    return new,dict(counts)
def view(task,events,slot='current'):
    clean,counts=aliases(task,events);result=[]
    for i,row in enumerate(clean,1):
        role=row[0]
        if role=='call':actor='assistant';payload=packed({'tool':row[1],'arguments':row[2]})
        elif role=='tool':actor='tool';payload=packed({'tool':row[1],'result':row[2],'error':row[3]})
        else:actor=role;payload=row[1]
        result.append([f'e{i:03}',actor,payload])
    return {'id':slot,'events':result},counts
