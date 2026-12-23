"""Passive retrieval of four pre-registered immutable static files. Never reveal the hidden scalar outcomes."""
import hashlib
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit, unquote

from register import HERE,EXP,REV,D,write
sys.path.insert(0,str(EXP/'scale_v27_dev/appworld_scope'))
from explorer import field_offsets,space
sys.path.insert(0,str(EXP/'scale_v2_dev/admission/web'))
from structural_check import tree,action


def can(val):
    return json.dumps(val,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()


def fields(buf, d, keys):
    return {k:json.loads(buf[slice(*d[k])]) for k in keys if k in d}


def load_src(r):
    role = next(k for k, v in json.loads((HERE/'registration.lock.json').read_bytes())['roles'].items() if r==v)
    headers=json.loads((HERE/'headers.json').read_bytes())[role]
    size=headers['bytes']
    assert size<=64*1024*1024
    url='https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/resolve/'+REV+'/'+r['path']
    chunk=2*1024*1024
    def piece(start):
        stop=min(start+chunk,size)-1
        for retry in range(3):
            try:
                req=Request(url+'?workarena_v32_range='+str(start),headers={'Range':f'bytes={start}-{stop}','User-Agent':'registered-bounded-field-audit','Accept-Encoding':'identity'})
                with urlopen(req,timeout=35) as rr:
                    assert rr.status==206 and rr.headers.get('Content-Range')==f'bytes {start}-{stop}/{size}'
                    data=rr.read(stop-start+2)
                assert len(data)==stop-start+1
                return data
            except (OSError,AssertionError):
                if retry==2:raise
                time.sleep(retry+0.5)
    with ThreadPoolExecutor(max_workers=4) as pool:b=b''.join(pool.map(piece,range(0,size,chunk)))
    assert len(b)==size and D(b[:8192])==headers['first_8192_sha256']
    return b,url


def one(pair):
    role,r=pair;b,url=load_src(r)
    root,_=field_offsets(b,0); m=fields(b,root,('goal','seed','agent'))
    assert m['agent']==r['model'] and m['seed'] is not None and isinstance(m['goal'],str)
    goal=m['goal'].strip()
    order_only=bool(re.search(r'\bsort\b',goal,re.I)) and bool(re.search(r'catalog',goal,re.I))
    # Publish the goal only if every word is a permitted ordinary list/sort UI literal.
    allow_words=set('a an and ascending baseline by catalog column descending direction field first following for go in is it item items list name number of on order please price priority product quantity request short sort the then this to type unit updated view visible created creation date description model category active availability available can be ordered cost recurring frequency service number code start end sorting from z that with you should catalogitem use as true false'.split())
    tokens=set(re.findall(r"[A-Za-z]+",goal.lower()))
    safe_goal=goal if order_only and tokens<=allow_words and not re.search(r'@|https?:|\d{4,}',goal) else None
    i=space(b,root['steps'][0]+1); structural=[];actions=[];receipts=[];initial={}; steps=[]
    sort_value=re.compile(r'(?i)(?:ORDERBYDESC|ORDERBY)([a-z_][a-z0-9_]{0,48})')
    while b[i]!=93:
        f,end=field_offsets(b,i)
        ob=fields(b,f,['num','url','action','axtree','open_pages_urls','last_action_error']); n=ob['num']
        assert n==len(steps) and isinstance(ob['axtree'],str) and ob['axtree'].strip()
        ax=tree(ob['axtree']);v=unquote(unquote(ob['url']))
        if n==0:
            initial={'page_path_sha256':D(urlsplit(v).path.encode()),'normalized_tree_sha256':D(ax.encode()),
                     'title_sha256':D(ax.splitlines()[0].encode())}
        structure={'n':n,'url_path':urlsplit(v).path,'ax':D(ax.encode()),'action':action(ob['action']),
                   'error':D((ob['last_action_error'] or '').encode())}
        structural.append(structure)
        if ob['action'] is not None:actions.append(action(ob['action']))
        # Only public sortable field identifiers, numeric step numbers and counts survive projection.
        state_text='\n'.join([v, *[unquote(unquote(t)) for t in ob.get('open_pages_urls',[]) if isinstance(t,str)]])
        controls=[(z[0].lower(), z[1].lower()) for z in re.findall(r'(?i)(ORDERBYDESC|ORDERBY)([a-z_][a-z0-9_]{0,48})',state_text)]
        marker=any(re.search(r'(?i)\b(sorted ascending|sorted descending|aria-sort)\b',l) for l in ax.splitlines())
        receipts.append({'step':n,'sort_parameters':list(dict.fromkeys(controls)),'explicit_sort_state_text':marker,
                         'nonempty_last_error':bool(ob['last_action_error'])})
        steps.append(n);i=space(b,end);i=space(b,i+1) if b[i]==44 else i
    assert len(structural)>=1
    return role,{'model':r['model'],'static_url':url,'raw_sha256':D(b),'bytes':len(b),'goal_sha256':D(goal.encode()),
                'seed_sha256':D(can(m['seed'])),'safe_public_goal':safe_goal,'ordinary_sort_request':order_only,
                'start':initial,'step_count':len(structural),'actions':len(actions),'native_nonempty_step_observations':len(steps),
                'terminal_action_absent':structural[-1]['action'] is None,'observable_sequence_sha256':D(can(structural)),
                'actions_sha256':D(can(actions)),'sort_state_witnesses':receipts,'outcome_fields_read':0}


def main():
    reg=json.loads((HERE/'registration.lock.json').read_bytes());assert D((HERE/'registration.lock.json').read_bytes())=='b822ae67803669e07e900cf3e37a6020433ef0c7e751ae9c3ac3104b4caeada1'
    with ThreadPoolExecutor(max_workers=4) as ex:r=dict(ex.map(one,reg['roles'].items()))
    data={'task':reg['task'],'roles':r,'distinct':{name:len({t[name] for t in r.values()}) for name in ['model','seed_sha256','goal_sha256','observable_sequence_sha256','actions_sha256']},'start_distinct':{name:len({t['start'][name] for t in r.values()}) for name in next(iter(r.values()))['start']}}
    write('native.json',data)
    print(data['distinct'],data['start_distinct'],[(k,v['step_count'],sum(bool(z['sort_parameters']) or z['explicit_sort_state_text'] for z in v['sort_state_witnesses']),v['safe_public_goal']) for k,v in r.items()])
if __name__=='__main__':main()
