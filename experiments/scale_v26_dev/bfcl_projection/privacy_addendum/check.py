"""Mask repeated known public birthdates outside typed/labelled DOB: no new value links from coincidence."""
from pathlib import Path
import json
import re
import sys
from collections import Counter,defaultdict
from copy import deepcopy
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from audit_overlay import HERE,V2,read,sources,sha,save,hashfile,apply_edits
from date_alias import SURFACE,TEXT,normalized

def clean(value,known,edits,path):
    if isinstance(value,dict):
        return {k:clean(v,known,edits,path+(k,)) for k,v in value.items()}
    if isinstance(value,list):
        return [clean(v,known,edits,path+(i,)) for i,v in enumerate(value)]
    if not isinstance(value,str):
        return value
    def sub(m):
        tag=known.get(normalized(m.group()))
        if not tag:return m.group()
        # A format parenthesis following the explicit alias carries the same typed operand.
        # Otherwise the mask intentionally preserves no cross-field identity: equal lexical
        # dates can refer to an unrelated trip, transaction, or different person.
        preceding=value[:m.start()]
        adjacent=bool(re.search(re.escape(tag)+r'\s*\(\s*$',preceding))
        new=tag if adjacent else '[date-withheld]'
        edits.append(dict(path=list(path),start=m.start(),end=m.end(),replacement=new,
                          context='same-date parenthetical immediately after existing DOB alias' if adjacent else 'unlabelled repeat; identity unspecified'))
        return new
    return SURFACE.sub(sub,value)

def main():
    cat=read(V2/'source_index.json')['catalog'];b=read(V2/'source_plan.json')['catalog']
    raw=sources.get(cat['source'],cat['bytes'],b['catalog_blob'])
    assert sha(raw)==cat['sha256']
    old=read(HERE/'patches.json')['files']
    sourcesets={'original':HERE,'additional':HERE.parent/'bfcl_pool'}
    assert all(hashfile(folder/'material.lock.json')==h for folder,h in [(HERE,'70d130a78c95a4df7c75158d6426d48d4693bdbb3d9cff4603bfe637fda986ec'),(sourcesets['additional'],'9e008fc5b384962348de849816f81af83d0427dca406118ab79fa3efc6582b66')])
    known={}
    for r in old:
        if not r['file'].startswith('tasks/'):continue
        a=r['source'];line=raw[a['offset']:a['offset']+a['length']]
        assert sha(line)==a['line_sha256']
        d=sources.Document(line);f=d.fields();task=d.scalar(f['id'])
        vals={}
        for turn in sources.field(d,f,'question'):
            for msg in turn:
                if msg['role']!='user':continue
                for m in TEXT.finditer(sources.clean_user(msg['content'])):
                    v=normalized(m['value'])
                    if v is not None and v not in vals:vals[v]=f'[birth-public-{len(vals)+1:02d}]'
        known[task]=vals
    positions=[('original',r['file']) for r in old]
    positions.extend(('additional',s) for s in read(sourcesets['additional']/'material.lock.json')['files'] if s.startswith('support/'))
    assert len(positions)==216
    rows=[]; n=Counter()
    for group,f in positions:
        path=sourcesets[group]/f
        data=read(path); new=deepcopy(data); edits=[]
        for k in ('user_turns','initial_config'):
            if k in data:new[k]=clean(data[k],known[data['task']],edits,(k,))
        for i,e in enumerate(data.get('events',[])):
            for k in ('text','args','result','state'):
                if k not in e:continue
                samples=[]
                new['events'][i][k]=clean(e[k],known[data['task']],samples,('events',i,k))
                edits.extend(dict(s,event=e['id']) for s in samples)
        assert apply_edits(data,edits)==new
        if edits:
            name='privacy_addendum/'+group+'/'+f
            out=save(name,new)
            rows.append(dict(source_group=group,file=f,base_sha256=hashfile(path),replacement_file=name,replacement_sha256=out,edits=edits))
            n[group]+=len(edits)
    report=dict(source_rows=rows,already_pinned_public_catalog_bytes=len(raw),inspected_objects={'original':140,'additional':76},edited_spans=dict(n),
                common_material_replaced=False,limits='Scan recognized complete source-calendar birth-date spellings only. Fallback protects a date without declaring its context or binding it to a traveler. No individual date or date digest retained.')
    save('privacy_addendum/results.json',report)
    print('affected',[(r['source_group'],r['file'],[(e.get('event'),e['context']) for e in r['edits']]) for r in rows])
if __name__=='__main__':
    main()
