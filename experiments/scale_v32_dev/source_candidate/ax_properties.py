"""Check recorded native accessibility properties in the eight fixed screen boundaries."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import re
from boundary_views import getrange
from native_check import fields,field_offsets
from register import HERE,D,write


def inspect(raw, step):
    if step == 0:
        off=re.search(rb'"steps"\s*:\s*\[\s*(\{)',raw).start(1)
    else:
        off=list(re.finditer(rb'(?m)\{\s*"num"\s*:\s*30\s*,',raw))[-1].start()
    offsets,_=field_offsets(raw,off)
    items=fields(raw,offsets,('axtree_obj',))
    root=items.get('axtree_obj')
    if isinstance(root,str):
        root=json.loads(root)
    counts=Counter()
    def visit(x):
        if isinstance(x,list):
            for v in x:visit(v)
        if isinstance(x,dict):
            for k,v in x.items():
                if str(k).lower() in ('aria-sort','sort','sortdirection','sort_direction','orderby','orderbydesc'):
                    counts['sort_field_name']+=1
                if k=='name' and isinstance(v,str) and v.lower() in ('aria-sort','sort','sortdirection','sort_direction','orderby','orderbydesc'):
                    counts['sort_property_name']+=1
                visit(v)
    visit(root)
    return dict(step=step,native_ax_object_type=type(root).__name__,native_ax_object_nonempty=bool(root),sort_field_count=counts['sort_field_name'],sort_named_property_count=counts['sort_property_name'])

def one(job):
    role,boundary,which,raw_hash=job
    meta=json.loads((HERE/'native.json').read_bytes())['roles'][role]
    size=meta['bytes']; start=0 if which==0 else size-2*1024*1024
    raw=getrange(meta['static_url'],start,start+2*1024*1024-1,size)
    assert D(raw)==raw_hash
    return role,boundary,inspect(raw,which)

if __name__=='__main__':
    b=json.loads((HERE/'boundaries.json').read_bytes())['roles']
    jobs=[(role,bd,step,key[loc]) for role,key in b.items() for bd,step,loc in (('first',0,'prefix_sha256'),('last',30,'suffix_sha256'))]
    with ThreadPoolExecutor(max_workers=8) as ex:results=list(ex.map(one,jobs))
    out={role:{} for role in b}
    for role,bd,val in results:out[role][bd]=val
    write('ax_properties.json',out)
    print(out)
