"""Local-only researcher display of deidentified utterances. Numerical business terms unchanged."""
import json,re,hashlib
def parsed(x):
    if isinstance(x,str):
        try:return json.loads(x)
        except ValueError:return x
    return x
def scrub_map(rows):
    mask={}
    def walk(x):
        if isinstance(x,list):
            for v in x:walk(v)
        if isinstance(x,dict):
            for k,v in x.items():
                if k in ('user_id','reservation_id','payment_id','first_name','last_name','email','phone','dob','address') and isinstance(v,str) and len(v)>2:
                    mask[v]=('person' if k in ('first_name','last_name') else k)+'-'+hashlib.sha256(v.casefold().encode()).hexdigest()[:5]
                else:walk(v)
    for _,e in rows:
        if e[0] in ('tool','call'):walk(parsed(e[2]))
    return mask
def safe(x,mask):
    s=str(x)
    for a,b in sorted(mask.items(),key=lambda kv:-len(kv[0])):s=re.sub(re.escape(a),b,s,flags=re.I)
    s=re.sub(r'\b[A-Za-z._]+_[A-Za-z._]+_\d+\b','[account]',s)
    return s
def overview(row):
    m=scrub_map(row)
    for eid,e in row:
        if e[0] in ('user','assistant'):print(eid,e[0],safe(e[1],m)[:1000].replace('\n',' '))
        elif e[0]=='call':print(eid,'CALL',e[1],safe(e[2],m)[:300])
        else:
            v=parsed(e[2]);print(eid,'RECEIPT',e[1],str(list(v))[:145] if isinstance(v,dict) else (safe(v,m)[:150] if len(str(v))<300 else 'list or long'))
