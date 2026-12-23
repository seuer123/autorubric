"""Project selected public Q fields. Skip all other values using lexical JSON spans."""
from pathlib import Path
from hashlib import sha1,sha256
from urllib.request import Request,urlopen
from urllib.error import URLError
import base64,json,sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
EXP=BASE.parents[1]
sys.path.insert(0,str(EXP/'scale_v2_dev/source_expansion'))
from project_json import Document

def h(v):return sha256(v).hexdigest()
def canon(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def load(name):return json.loads((HERE/name).read_bytes())

def fixed_get(meta):
    url=f"https://raw.githubusercontent.com/{meta['repo']}/{meta['revision']}/{meta['path']}"
    for addr in [url,f"https://api.github.com/repos/{meta['repo']}/git/blobs/{meta['blob']}",url]:
        try:
            with urlopen(Request(addr,headers={'User-Agent':'inert-one-query-reader'}),timeout=12) as f:raw=f.read()
            if addr!=url:raw=base64.b64decode(json.loads(raw)['content'])
            break
        except (URLError,TimeoutError) as ex: error=ex
    else:raise error
    assert len(raw)==meta['bytes'] and sha1(b'blob '+str(len(raw)).encode()+b'\x00'+raw).hexdigest()==meta['blob']
    return raw

def visible(doc,span):
    items=[]
    for idx,pos in enumerate(doc.array(span)):
        fields=doc.fields(pos[0]);role=doc.scalar(fields['role'])
        if role not in ('user','assistant','tool'):continue
        row={'id':f'm{idx:03}','role':role}
        if 'content' in fields:row['text']=doc.scalar(fields['content'])
        if 'tool_calls' in fields and doc.raw[fields['tool_calls'][0]]==91:
            calls=[]
            for cp in doc.array(fields['tool_calls']):
                c=doc.fields(cp[0]);f=doc.fields(c['function'][0])
                calls.append({'call_id':doc.scalar(c['id']),'name':doc.scalar(f['name']),'args':json.loads(doc.scalar(f['arguments']))})
            row['calls']=calls
        if 'tool_call_id' in fields:row['receipt_for']=doc.scalar(fields['tool_call_id'])
        items.append(row)
    return items

def role(task):
    pin=load('allowed.json');lp=BASE/'registration.lock.json'
    assert h(lp.read_bytes())==pin['registration_sha256']=='5c1a419e5f3c8ee8113976df04e3d656b6f3d8b4be98b2cfc29bec0c4d385b05'
    assignment=BASE/'assignments/reader_b.json';assert h(assignment.read_bytes())==json.loads(lp.read_bytes())['files']['assignments/reader_b.json']==pin['assignment_sha256']
    a=json.loads(assignment.read_bytes());assert task in pin['tasks'] and sorted(x['task'] for x in a['rows'])==pin['tasks']==[21,26]
    q=next(x for x in a['rows'] if x['task']==task)['roles']['Q1'];raw=fixed_get({**q,'repo':a['repo'],'revision':a['revision']});doc=Document(raw);top=doc.fields()
    row=doc.fields(top['row'][0]);assert (doc.scalar(row['task']),doc.scalar(row['model']).replace('/','_'),doc.scalar(row['run']))==(task,q['model'],q['run'])
    events=visible(doc,top['messages']);final=doc.scalar(top['final_reply'])
    binding={'source_git_blob':q['blob'],'source_bytes':len(raw),'source_sha256':h(raw),'source_revision':a['revision'],'recorded_top_level_clock_present':'today' in top,'recorded_snapshots_present':all(k in top for k in ['before','after']),'public_visible_sha256':h(canon(events))}
    return binding,events,final
