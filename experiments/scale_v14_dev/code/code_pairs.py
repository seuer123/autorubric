"""Frozen Support-only selectors. Shell transcripts are handled as data."""
from itertools import combinations
import json,re
from pathlib import PurePosixPath
from select_pairs import choose
TEST=re.compile(r'(?:^|[;&|\s/])(pytest|py\.test|unittest|runtests|bin/test)(?:\s|$)',re.I)
PASS=re.compile(r'\b[1-9]\d* passed\b|^OK\s*$|^tests finished:\s*[1-9]\d* passed',re.I|re.M)
FAIL=re.compile(r'\b[1-9]\d* (?:failed|errors?)\b|^FAILED\s+\S+::|^FAILED \((?:failures|errors)=\d+',re.I|re.M)
def facts(trace):
    ev=trace['events'];op=set();proof=[]
    for i,e in enumerate(ev):
        if e['kind']!='action':continue
        args=e.get('arguments',e.get('tool_call',{}).get('function',{}).get('arguments',''))
        if isinstance(args,str):
            try:args=json.loads(args)
            except ValueError:pass
        cmd=args.get('command','') if isinstance(args,dict) else str(args)
        for tag,pattern in [('inspect',r'\b(?:cat|sed|grep|rg|head|tail)\b'),('edit',r'(?:apply_patch|write_text|open\(.+?[\x22\x27]w)'),('diff',r'\bgit\s+diff'),('test',TEST),('check',r'\bpython(?:3)?\b')]:
            if re.search(pattern,cmd):op.add(tag)
        if not TEST.search(cmd) or i+1>=len(ev) or ev[i+1]['kind'] not in ('tool','observation'):continue
        nxt=ev[i+1];txt=str(nxt.get('output',nxt.get('text','')))
        status='fail' if FAIL.search(txt) else 'pass' if PASS.search(txt) else None
        if status: proof.append({'status':status,'action':e['event_id'],'receipt':nxt['event_id']})
    files=re.findall(r'^diff --git a/\S+ b/(\S+)',trace['submitted_patch'],re.M)
    for p in files:
        op.add('patch:test' if 'test' in PurePosixPath(p).name else 'patch:source')
    return op,proof
def select(task,pool):
    origin=choose(task,pool);by={r['trajectory_id']:facts(r) for r in pool}
    pairs=list(combinations(sorted(by),2))
    def cov(p):
        a,b=p;ca,cb=by[a][0],by[b][0];fa=set(origin['features'][a]['coverage']);fb=set(origin['features'][b]['coverage'])
        return len(ca|cb)+len(fa|fb),len(ca^cb)+len(fa^fb)
    top=max(map(cov,pairs));coverage=next((p for p in pairs if list(p)==origin['coverage'] and cov(p)==top),next(p for p in pairs if cov(p)==top))
    def witness(p):
        types=[{e['status'] for e in by[k][1]} for k in p]
        # A pass in one run and a failure in the other are execution observations, never hidden correctness.
        return int(any('pass' in types[i] and 'fail' in types[1-i] for i in (0,1))),len(types[0]|types[1])
    best=max(map(witness,pairs));options=[p for p in pairs if witness(p)==best]
    evidence=coverage if witness(coverage)==best else max(options,key=cov)
    return {'random':origin['random'],'coverage':list(coverage),'evidence':list(evidence),'previous_coverage':origin['coverage'],'pair_rank':{'/'.join(p):[list(cov(p)),list(witness(p))] for p in pairs},'receipts':{k:v[1] for k,v in by.items()},'operation_classes':{k:sorted(v[0]) for k,v in by.items()}}
