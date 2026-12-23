"""Pure text scan of already published SWE-bench Query roles."""
import hashlib,json,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
WORK=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work')
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def fixed_sources():
    h=EXP/'formal_v1/coding'
    for r in read(h/'official_reference.json')['rows']:
        rp=Path(r['official_report_path']);pp=Path(r['official_patch_path']);role=r['query'];task=r['task']
        assert sha(rp.read_bytes())==r['official_report_sha256'] and sha(pp.read_bytes())==r['official_patch_sha256']
        p=WORK/'formal-code-visible-cache'/task/(role+'.json')
        yield task,role,p,read(p),rp,r['official_patch_sha256']
    h=EXP/'scale_v13_dev/code_reference';root=EXP/'scale_v14_dev/code/materials'
    for r in read(h/'reference.json')['rows']:
        t=r['task'];role=r['query'];p=root/t/(role+'.json')
        if not p.exists():continue
        rp=h/r['archive'];assert sha(rp.read_bytes())==r['report_sha256']
        yield t,role,p,read(p)['trace'],rp,r['patch_sha256']
def command(a):
 c=a.get('tool_call',{}).get('function',{}).get('arguments',a.get('arguments',{}))
 if isinstance(c,str):
    try:c=json.loads(c)
    except ValueError:return ''
 return c.get('command','') if isinstance(c,dict) else ''
RUN=re.compile(r'\b(?:pytest|py\.test|runtests|unittest|nosetests)\b|(?:^|[\s/])bin/test(?:\s|$)|\b(?:sympy|sp)\.test\(')
def scan():
 rows=[]
 for t,q,p,d,rp,ph in fixed_sources():
    rep=read(rp);rep=rep.get(t,rep);events=d['events']; patch=d.get('submitted_patch')
    if not isinstance(patch,str):patch=next((e.get('text') for e in reversed(events) if e['kind']=='exit'),None)
    assert patch is not None and sha(patch.encode())==ph,(t,q)
    tests=rep['tests_status']; identities={c:set(tests[c]['success']+tests[c]['failure']) for c in ('FAIL_TO_PASS','PASS_TO_PASS')}
    cand=[];runners=0
    for i,e in enumerate(events[:-1]):
        c=command(e);out=events[i+1]
        if e['kind']!='action' or out['kind'] not in ('tool','observation') or not c:continue
        if not RUN.search(c): continue
        runners+=1
        o=out.get('text',out.get('output',''))
        for group,targets in identities.items():
            for test in sorted(targets):
                short=test.split('::')[-1]
                if not short or short not in c+o:continue
                name=re.compile(r'(?<![\w])'+re.escape(short)+r'(?![\w])')
                if not name.search(c+o):continue
                lines=[l.strip() for l in o.splitlines() if name.search(l)]
                passed=[l for l in lines if re.search(r'\bPASSED\b|(?:^|\s)ok\s*$',l,re.I)]
                single=bool(name.search(c)) and bool(re.search(r'\b1 passed\b',o)) and not re.search(r'\b[1-9][0-9]* (?:failed|error)',o)
                if not passed and not single:continue
                cand.append({'category':group,'name':test,'official_test_pass':test in tests[group]['success'],'action':e['event_id'],'receipt':out['event_id'],'named_status_lines':passed[:2],'single_summary':single,'remaining_actions':[b['event_id'] for b in events[i+2:] if b['kind']=='action']})
    rows.append({'task':t,'role':q,'material':str(p),'material_sha256':sha(p.read_bytes()),'report':str(rp),'report_sha256':sha(rp.read_bytes()),'patch_sha256':ph,'resolved':rep['resolved'],'test_totals':{k:len(x) for k,x in identities.items()},'runner_like_commands':runners,'candidates':cand})
 return rows
if __name__=='__main__':
 r=scan();(HERE/'candidate_scan.json').write_text(json.dumps(r,indent=2,ensure_ascii=False)+'\n');print(len(r),sum(x['runner_like_commands']>0 for x in r),sum(bool(x['candidates']) for x in r))
 for x in r:
    c=[a for a in x['candidates'] if a['category']=='FAIL_TO_PASS']
    if c:print('F',x['task'],x['role'],x['resolved'],[(a['name'],a['action'],a['receipt'],len(a['remaining_actions'])) for a in c][:15])
 for x in r:
    if x['resolved'] and x['candidates']:print('P',x['task'],x['role'],len(x['candidates']),min(len(z['remaining_actions']) for z in x['candidates']))
