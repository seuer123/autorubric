"""Render only admitted new roles. Native state/value hashes and event identifiers remain source-bound."""
from collections import Counter
import importlib.util
import re
from pathlib import Path
from materialize import *

def private_values(v,key='',out=None):
    if out is None:out=set()
    if isinstance(v,dict):
        for k,value in v.items():
            if key in ('credit_card_list','booking_record','booking_history') and isinstance(value,dict):out.add((key,str(k)))
            private_values(value,k,out)
    elif isinstance(v,list):
        for x in v:private_values(x,key,out)
    elif v2.FIELD.fullmatch(key) and v is not None and v!='':out.add((key,str(v)))
    return out

def text_values(v):
    if isinstance(v,dict):
        for k,x in v.items():
            yield str(k);yield from text_values(x)
    elif isinstance(v,list):
        for x in v:yield from text_values(x)
    elif isinstance(v,str):yield v

def privacy_check(raw,projected,fixture):
    values=private_values(fixture);surface=[]
    for event,out in zip(raw,projected):
        for k in ('args','result','state','text'):
            if k in event:
                if k!='text':private_values(event[k],out=values)
                surface.extend(text_values(out[k]))
    needle='\n'.join(surface);problems=Counter()
    for key,val in values:
        if len(val)<3 or val.lower() in v2.AMBIGUOUS|{'none','null','default','standard','test','user','false','true'}:continue
        if val.isdigit() and len(val)<6:continue
        if re.search(r'(?<![A-Za-z0-9])'+re.escape(val)+r'(?![A-Za-z0-9])',needle,re.I):problems[key]+=1
    return problems

def v2_projection(tid,card,raw):
    shared=v2.task_identity(tid,card)
    masks=v2.Redactor(tid);masks.discover(card['fixture'])
    for e in raw:
        for k in ('args','state','result'):
            if k in e:masks.discover(e[k])
    masks.prepare()
    visible=[]
    for e in raw:
        out=dict(e)
        for k in ('text','args','state','result'):
            if k in e:out[k]=(shared if e['kind']=='user' else masks).clean(e[k])
        visible.append(out)
    return visible,masks,shared

def preflight():
    study={r['task']:r for r in read(HERE/'structural_admission.json')['rows']}
    groups=Counter();surface=Counter()
    for tid,card,expected,docs in iter_cases():
        for s in study[tid]['eligible_slots']:
            ep=raw_episode(tid,s,card,docs);raw=ep['events']; vis,_,_=v2_projection(tid,card,raw)
            assert [e['text'] for e in vis if e['kind']=='user']==read(OLD/'v2/tasks'/(tid+'.json'))['user_turns']
            bad=privacy_check(raw,vis,card['fixture'])
            groups[s]+=1
            if bad:surface.update(bad)
    print('preflight',dict(groups),'distinct protected field indicators',dict(surface))
if __name__=='__main__':preflight()
