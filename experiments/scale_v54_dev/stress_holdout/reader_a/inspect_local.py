"""Local RAM-only view. No hidden results; exclude private payloads."""
import json,re
def val(e):
    s=e.get('content')
    try:return json.loads(s)
    except (TypeError,ValueError):return s or ''
def limited(s):
    return re.sub(r'\b[\w.+-]+@[\w.-]+\.[\w-]+\b|\b(?:00|50|70|80|a0)[a-zA-Z0-9]{10,18}\b','[record]',str(s))
def brief(X,t,limit=320):
    for e in X[t][0]:
        x=val(e);cs=e.get('calls',[])
        if e['role']=='tool':
            s=({'keys':list(x)[:7],**{k:x[k] for k in ('success','total_rows','error','message') if k in x}} if isinstance(x,dict) else 'list '+str(len(x)) if isinstance(x,list) else str(x)[:200])
        else:s=x
        print(e['event'],e['role'],limited(s).replace('\n',' ')[:limit],','.join(y['name']+' '+str(list(y.get('args',{}).get('fields',{}))) for y in cs))
def scope(X,t,j):return next(z for z in X[t][0] if z['event']==f'm{j:03d}')
def snap(doc,when,obj,rid,fields):
    time=doc.fields().get(when)
    if not time:return {'found_snapshot':False}
    objects=doc.fields(time[0]); table=objects.get(obj)
    if not table:return {'found_snapshot':True,'found_object_type':False}
    target=doc.fields(table[0]).get(rid)
    if not target:return {'found_snapshot':True,'found_object_type':True,'found_record':False}
    record=doc.fields(target[0])
    return {'found_snapshot':True,'found_object_type':True,'found_record':True,'values':{k:doc.scalar(record[k]) for k in fields if k in record}}
