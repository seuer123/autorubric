"""Compact transient reading helpers; only already-filtered, role-local public information."""
import re
from collections import Counter
def extract(cases,task):
    _,rows,_=cases[task]
    return {int(e[1:]):(a,p,t) for e,a,p,t,_ in rows}
def brief(cases):
    for task,(p,rows,b) in cases.items():
        print(task,b.get('query'),len(rows),'goal:',(p or '')[:2400], 'finish:',[(e,t[:420]) for e,a,m,t,_ in rows if a=='assistant'], 'actions',b.get('clipped_payloads'),b.get('technical_missing'))
def trace(cases,task,limit=180,skipnav=True):
    _,rows,_=cases[task]
    for e,a,m,t,_ in rows:
        if e=='e004' or a in ('user','event'):continue
        if a=='call' and skipnav and m['kind']=='browse_interactive' and not re.search('fill|Enter|send|type',t,re.I):continue
        if a=='tool' and m['kind']=='browse':continue
        print(e,a,m.get('kind'),t[:limit].replace('\n',' | '))
def nav(cases,t):
    _,rows,_=cases[t];last=None
    for e,a,m,text,_ in rows:
        if a!='tool' or m['kind']!='browse':continue
        heading=re.findall(r'(?m)^#\s+([^\n]+)',text)
        page=(m.get('page','').split('?')[0],tuple(x.strip() for x in heading))
        if page!=last:print(e,m.get('flags'),page[0][-55:],page[1][-2:]);last=page
def selected(cases,t,ids,pattern):
    D=extract(cases,t)
    for i in ids:
        a,m,s=D[i]; hit=[w.strip() for w in s.splitlines() if re.search(pattern,w,re.I)]
        print(i,a,len(s),[(w[:290]) for w in hit][-18:])
