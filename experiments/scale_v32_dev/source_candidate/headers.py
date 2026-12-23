"""Read only the beginning of each fixed role for early goal/seed verification; no label value parsed."""
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen,Request
from urllib.parse import quote
import re,json
from register import HERE,D,REV,write
from native_check import can

def fetch(pair):
    role,r=pair;p=r['path'];u='https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/resolve/'+REV+'/'+p+'?partial=v32'
    with urlopen(Request(u,headers={'Range':'bytes=0-8191','User-Agent':'registered-bounded-field-audit'}),timeout=18) as f:
        b=f.read(8193);assert f.status==206 and len(b)==8192
        size=int(f.headers['Content-Range'].rsplit('/',1)[-1])
    fields={}
    for name in ('goal','seed','agent'):
        m=re.search(rb'"'+name.encode()+rb'"\s*:\s*("(?:[^"\\]|\\.)*"|[0-9]+)',b)
        if m:
            o=json.loads(m[1]);fields[name]=D(o.strip().encode()) if name=='goal' else D(can(o))
    return role,dict(bytes=size,first_8192_sha256=D(b),header_identity_hashes=fields,url=u)
if __name__=='__main__':
    r=json.loads((HERE/'registration.lock.json').read_bytes())
    with ThreadPoolExecutor(max_workers=4) as ex: o=dict(ex.map(fetch,r['roles'].items()))
    write('headers.json',o)
    print([(k,v['bytes'],v['header_identity_hashes']) for k,v in o.items()])
