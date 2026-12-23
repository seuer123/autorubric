"""Q-only selective static source reader. Returned source values remain process local."""
from collections import Counter
from hashlib import sha1,sha256
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import URLError
import base64,json,sys
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[2]
sys.path.insert(0,str(EXP/'scale_v2_dev'/'source_expansion'))
from project_json import Document
def H(x):return sha256(x).hexdigest()
def read(p):return json.loads(p.read_bytes())
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def store(p,value):
    b=(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
    return H(b)
def get_blob(repo,rev,path,blob,n):
    source=f'https://raw.githubusercontent.com/{repo}/{rev}/{path}'
    for url in (source,f'https://api.github.com/repos/{repo}/git/blobs/{blob}',source):
        try:
            with urlopen(Request(url,headers={'User-Agent':'static-evidence-reader'}),timeout=12) as response:
                transport=response.read(n*2+16384)
            raw=base64.b64decode(json.loads(transport)['content']) if 'api.github.com/' in url else transport
            assert len(raw)==n and sha1(b'blob '+str(n).encode()+b'\0'+raw).hexdigest()==blob
            return raw
        except (URLError,TimeoutError) as exc:last=exc
    raise last
def project(raw,meta,task):
    doc=Document(raw);top=doc.fields();row=doc.fields(top['row'][0]);ids={k:doc.scalar(row[k]) for k in ('task','model','run')}
    assert str(ids['task'])==str(task) and ids['model'].replace('/','_')==meta['model'].replace('/','_') and ids['run']==meta['run']
    events=[];private=set()
    for i,span in enumerate(doc.array(top['messages'])):
        f=doc.fields(span[0]);role=doc.scalar(f['role'])
        if role not in ('assistant','tool','user'):continue
        cid=doc.scalar(f['tool_call_id']) if 'tool_call_id' in f else None
        if role=='tool' and cid in private:continue
        e={'event':f'm{i:03d}','role':role}
        if cid:e['call_id']=cid
        if 'content' in f:e['content']=doc.scalar(f['content'])
        if 'tool_calls'in f and raw[f['tool_calls'][0]]==91:
            items=[]
            for span in doc.array(f['tool_calls']):
                fields=doc.fields(span[0]);fn=doc.fields(fields['function'][0]);cid=doc.scalar(fields['id']);name=doc.scalar(fn['name'])
                if name.lower() in ('think','reasoning','scratchpad'):private.add(cid);continue
                items.append({'id':cid,'name':name,'args':json.loads(doc.scalar(fn['arguments']))})
            if items:e['calls']=items
        events.append(e)
    ids=[c['id'] for e in events for c in e.get('calls',[])]
    receipts=[e['call_id'] for e in events if e.get('call_id')]
    assert len(ids)==len(set(ids)) and len(receipts)==len(set(receipts))
    final=doc.scalar(top['final_reply'])
    return events, final, sorted(set(ids)^set(receipts))
