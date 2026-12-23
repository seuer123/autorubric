from concurrent.futures import ThreadPoolExecutor
from source import HERE,json,sha,load
from material_proof import summarize
from judgments import J
from evidence import check

def emit(names,queries,check_only=False):
    gate=json.loads((HERE/'reader_gate.lock.json').read_bytes());meta={};rows=[]
    for t,(p,q,b) in zip(names,queries):
        inventory=summarize(p,q,b); meta[t]=inventory;inventory['verified_task_facts']=check(t,q)
        for e,r in zip(('task_completion','reports'),J[t]):
            rows.append(dict(task=t,query='Q1',endpoint=e,**r))
    payload=dict(shard='reader_a',registration_sha256=gate['registration_sha256'],
                 reader_gate_sha256=sha((HERE/'reader_gate.lock.json').read_bytes()),sources=meta,rows=rows)
    data=(json.dumps(payload,ensure_ascii=False,indent=2)+'\n').encode()
    f=HERE/'reference.json'
    if f.exists() or check_only: assert data==f.read_bytes()
    else:f.write_bytes(data)
    print(len(rows),sha(data))
if __name__=='__main__':
    import sys
    if sys.argv[1:]!=['--source']:raise SystemExit('To replay the exact twelve public objects, use --source')
    names=list(json.loads((HERE/'allowlist.json').read_bytes())['objects'])
    with ThreadPoolExecutor(3) as pool:emit(names,list(pool.map(load,names)),True)
