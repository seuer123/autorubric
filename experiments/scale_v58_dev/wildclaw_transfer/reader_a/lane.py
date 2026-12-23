"""Read only the three registered Q1s and published Prompt sections for reader A."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[2]
V56=EXP/'scale_v56_dev/wildclaw_projection'
RESERVE='fe5373aceb731e6a8632194b0ee0a6512c5f724779139898eb9b16a403b9dcf8'
READER='192619a54c2fc0ab9a3a7805aa3df3de23c0585cc20738ab026100fab83d6200'
PROJECTOR='3b2be90e50cdf602d8819bdcd72bf3934ae2b649fe85493f85a06bc8117374ac'
ASSIGN=('01_Productivity_Flow_task_2_table_tex_download','01_Productivity_Flow_task_4_2022_conference_papers','01_Productivity_Flow_task_5_wikipedia_biography')
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def load_module(p,pin,name):
    assert sha(p.read_bytes())==pin
    spec=importlib.util.spec_from_file_location(name,p);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module
v55=load_module(EXP/'scale_v55_dev/wildclaw_support/inspect_queries.py',READER,'registered_v55_source')
v56=load_module(V56/'projector.py',PROJECTOR,'registered_v56_projector')
def allowed():
    b=(V56/'next_transfer_reservation.json').read_bytes();assert sha(b)==RESERVE
    r=json.loads(b);rows=r['roles'][:3];assert [x['task'] for x in rows]==list(ASSIGN)
    return {x['task']:x for x in rows}
def get_prompt(task):
    row=allowed()[task]; path,blob,n=row['definition']
    fixed='https://raw.githubusercontent.com/InternLM/WildClawBench/3d22dcf20b2cba1b56f2784cc0265ef566ef6402/'
    with urlopen(fixed+quote(path),timeout=30) as h:b=h.read(n+1)
    assert len(b)==n and hashlib.sha1(f'blob {n}\0'.encode()+b).hexdigest()==blob
    match=re.search(r'^## Prompt\s*\n(.*?)(?=^## [^#]|\Z)',b.decode(),re.M|re.S);assert match
    return match[1].strip(),sha(b),blob
def get_query(task):
    row=allowed()[task]['roles']['Q1']
    q=dict(model=row['model'],rfilename=row['rfilename'],size=row['source_bytes'],blobId=row['source_git_blob'])
    return v55.fetch({'task':task,'query':q})
def prompt_binding(opening, published):
    clean,n=re.subn(r'^\[(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{4}-\d\d-\d\d \d\d:\d\d UTC\] ','',opening,count=1)
    line,sep,rest=clean.partition('\n')
    runtime='Provide a complete, functional solution in a single pass with no placeholders.' in line
    target=rest.strip() if runtime else clean.strip()
    return dict(user_without_clock_sha256=sha(dump([{'text':clean,'type':'text'}])),runtime_clock_removed=bool(n),common_harness_line_removed=runtime,
                delivered_body_sha256=sha(target.encode()),published_prompt_sha256=sha(published.encode()),prompt_equal=target==published)
def coverage(packet,full,item):
    e=next(v for v in full['events'] if v['pos']==item['pos'])
    row=next((v for v in packet['events'] if v['pos']==e['pos']),None)
    if row is None:return False
    assert row['id']==e['id'] and row['role']==e['role']
    if 'call' in item:
        j=item['call'];src=dump(e['calls'][j]['arguments']);field=row['calls'][j]['arguments']
        assert e['calls'][j]['id']==row['calls'][j]['id']
    else:src=e['text'].encode();field=row['text']
    assert len(src)==field['source_bytes']
    for lo,hi,piece in field['parts']:assert src[lo:hi]==piece.encode()
    key=item['required'].encode()
    assert src.count(key)==1,(e['pos'],item['required'])
    left=src.index(key);right=left+len(key)
    return any(a<=left and right<=b for a,b,_ in field['parts'])
