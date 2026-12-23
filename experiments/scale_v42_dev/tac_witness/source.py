"""Exact allowlisted GET of an inert public task description and three archived support traces."""
import gzip, hashlib, json
from urllib.parse import quote
from urllib.request import Request, urlopen
from register import DIR, sha

REG='491e74ca33ba6c9fa14871983528af1f4e1ab63bc54992c8c3a8d07f7271f7ca'

def registry():
    b=(DIR/'registration.lock.json').read_bytes();assert sha(b)==REG
    return json.loads(b)

def read(role):
    assert role in ('prompt','S1','S2','S3')
    r=registry();item=r['prompt'] if role=='prompt' else r['roles'][role]
    url='https://raw.githubusercontent.com/'+item['repository']+'/'+item['revision']+'/'+quote(item['path'])
    with urlopen(Request(url,headers={'User-Agent':'bounded-public-archive-check'}),timeout=12) as response:
        b=response.read(item['size']+1)
    assert len(b)==item['size'] and hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==item['blob']
    if role=='prompt': return (b.decode(),sha(b))
    assert len(b)<100_000
    with gzip.GzipFile(fileobj=__import__('io').BytesIO(b)) as g: raw=g.read(1_000_001)
    assert len(raw)<1_000_001
    return (json.loads(raw),sha(b))
