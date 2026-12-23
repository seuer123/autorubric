"""Join an exact catalog ID to four pinned result archives without decoding any other task's content."""
import ast
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import catalog as c
P=c.HERE
selected=json.loads((P/'admission.json').read_bytes())['selected']
def one(arc):
    b=c.get(arc['url'],arc['size']);assert len(b)==arc['size'] and c.git(b)==arc['blob']
    ids=set();matched=[];start=0
    for line in b.splitlines(keepends=True):
        d=c.Document(line);f=d.fields()
        if 'id' in f:
            t=d.scalar(f['id']);ids.add(t)
            if t==selected:
                matched.append(dict(record_byte_offset=start,record_bytes=len(line),line_sha256=c.sha(line),top_fields=list(f)))
        start+=len(line)
    assert len(matched)==1
    return dict(**arc,archive_sha256=c.sha(b),ids=sorted(ids),row=matched[0])
def main():
    lock=json.loads((P/'registration.lock.json').read_bytes());assert all(c.sha((P/k).read_bytes())==v for k,v in lock['files'].items())
    arch=json.loads((P/'archives.json').read_bytes())
    with ThreadPoolExecutor(max_workers=4) as ex:out=list(ex.map(one,arch))
    a=json.loads((P/'catalog.json').read_bytes());wanted={r['task'] for r in a['index']}
    for r in out:r['indexed_class_subset_ids']=sorted(wanted&set(r.pop('ids')))
    c.put('structural_events.json',{'task':selected,'archives':out})
    for r in out:
        print(r['model_mode'], r['row']['record_bytes'], len(r['indexed_class_subset_ids']))
if __name__=='__main__':main()
