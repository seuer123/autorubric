"""Exact, task-local dictionary encoding of structured rows in native compare receipts."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json

def packed(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)

def nbytes(value):
    return len(packed(value).encode())

def receipt(role, text):
    if role!='tool' or not isinstance(text,str):
        return None
    x=json.loads(text)
    if isinstance(x,dict) and x.get('tool')=='compare' and isinstance(x.get('result'),dict) and isinstance(x['result'].get('compared'),list):
        assert packed(x)==text, 'Unrecognized JSON whitespace or escaping'
        return x
    return None

def walk(x):
    yield x
    if isinstance(x,(dict,list)):
        for v in x.values() if isinstance(x,dict) else x:
            yield from walk(v)

def encode(view):
    assert 'compare_dictionary' not in view
    bodies=[receipt(r,v) for _,r,v in view['events']]
    leaves=Counter();groups=Counter();specs={}
    for body in filter(None,bodies):
        for row in body['result']['compared']:
            for x in walk(row):
                if isinstance(x,str):
                    leaves[x]+=1
                elif isinstance(x,dict):
                    key=tuple(x)
                    if key not in specs:specs[key]=len(specs)
                if isinstance(x,(dict,list)) and x:
                    groups[packed(x)]+=1
    # Dictionary candidates pay for their own literal value and index references.
    # Stable order uses descending repetitions then lexical bytes; the source order remains inside each row.
    strings={};string_values=[]
    for val,count in sorted(leaves.items(),key=lambda z:(-z[1],z[0])):
        ref='~'+str(len(strings))
        if count>1 and count*nbytes(val)>nbytes(val)+1+count*nbytes(ref):
            strings[val]=ref;string_values.append(val)
    def leaf(x):
        if isinstance(x,str):
            return strings.get(x,('~'+x) if x.startswith('~') else x)
        return x
    # Tag compound rows with object/list type via a negative integer shape ID for objects.
    # Arrays with an initial negative integer use a null guard; guard null-headed arrays as well.
    def base(x):
        if isinstance(x,dict):
            return [-specs[tuple(x)]-1,*[base(y) for y in x.values()]]
        if isinstance(x,list):
            out=[base(z) for z in x]
            if out and (out[0] is None or type(out[0]) in (int,float) and out[0]<0):return [None,*out]
            return out
        return leaf(x)
    refs={};shared=[]
    for raw,count in sorted(groups.items(),key=lambda z:(-z[1],z[0])):
        if count<2:break
        node=base(json.loads(raw))
        ref='~@'+str(len(shared))
        if count*nbytes(node)>nbytes(node)+1+count*nbytes(ref):
            refs[raw]=ref;shared.append(node)
    def code(x):
        if isinstance(x,(dict,list)):
            ref=refs.get(packed(x))
            if ref is not None:return ref
        if isinstance(x,dict):
            return [-specs[tuple(x)]-1,*[code(y) for y in x.values()]]
        if isinstance(x,list):
            out=[code(y) for y in x]
            if out and (out[0] is None or type(out[0]) in (int,float) and out[0]<0):return [None,*out]
            return out
        return leaf(x)
    events=[]
    for original,body in zip(view['events'],bodies):
        if body is None:events.append(original);continue
        body['result']['compared']=[code(row) for row in body['result']['compared']]
        events.append([*original[:2],body])
    guide='Only compare receipt rows are encoded. A list starting at -n uses the ordered field names at fields[n-1]; subsequent items are the corresponding values. Other lists are literal, with a leading null guard removed once. ~N resolves to strings[N]; ~@N resolves to shared[N]; ~~ escapes a literal ~. All indices start at zero.'
    return {**view,'events':events,'compare_dictionary':{'format':guide,'fields':[list(k) for k in specs],'strings':string_values,'shared':shared}}

def decode(encoded):
    book=encoded['compare_dictionary'];fields=book['fields']
    def item(x):
        if isinstance(x,str) and x.startswith('~'):
            if x.startswith('~~'):return x[1:]
            if x.startswith('~@'):return item(book['shared'][int(x[2:])])
            return book['strings'][int(x[1:])]
        if isinstance(x,list):
            if x and type(x[0]) is int and x[0]<0:
                keys=fields[-x[0]-1]; assert len(keys)==len(x)-1
                return dict(zip(keys,(item(q) for q in x[1:])))
            if x and x[0] is None:x=x[1:]
            return [item(q) for q in x]
        return x
    events=[]
    for event,role,val in encoded['events']:
        if isinstance(val,dict):
            body=deepcopy(val);body['result']['compared']=[item(q) for q in body['result']['compared']]
            val=packed(body)
        events.append([event,role,val])
    return {k:(events if k=='events' else v) for k,v in encoded.items() if k!='compare_dictionary'}
