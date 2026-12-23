"""Seal shard A metadata from an explicitly communicated registration digest before fetching."""
from source import HERE, sha
import json
import re
import sys

def save(path,data):
    b=(json.dumps(data,indent=2)+'\n').encode()
    if path.exists():assert path.read_bytes()==b
    else:path.write_bytes(b)
    return sha(b)

def bind(expected):
    root=HERE.parent; fname='registration.lock.json'; raw=(root/fname).read_bytes()
    assert re.fullmatch('[0-9a-f]{64}',expected) and sha(raw)==expected
    lock=json.loads(raw)
    m=(root/'manifest.json').read_bytes(); assert sha(m)==lock['files']['manifest.json']
    manifest=json.loads(m)
    tasks=manifest['task_partition']['reader_a']
    rows={r['task']:r for r in manifest['tasks'] if r['reader']=='reader_a'}
    assert len(tasks)>0 and set(tasks)==set(rows) and len(tasks)==len(set(tasks))
    objects={}
    for t in tasks:
        r=rows[t]
        objects[t]={tag:{k:a[k] for k in ('repository','revision','path','size','blob')} for tag,a in
                    [('prompt',r['prompt']),('Q1',r['roles']['Q1'])]}
    h=save(HERE/'allowlist.json',dict(reader='reader_a',registration_sha256=expected,registration_filename=fname,
           manifest_sha256=sha(m),tasks=tasks,objects=objects))
    return save(HERE/'reader_gate.lock.json',dict(registration_sha256=expected,allowlist_sha256=h,
                      reader_protocol_sha256=sha((HERE/'protocol.json').read_bytes()),
                      reader_implementation_sha256=sha((HERE/'source.py').read_bytes()),
                      role_binding_implementation_sha256=sha((HERE/'bind.py').read_bytes())))
if __name__=='__main__':print(bind(sys.argv[1]))
