"""Compare four archived ordinary maintenance traces to four arms and official receipts, offline."""
from pathlib import Path
import hashlib,json,sys
H=Path(__file__).resolve().parent;E=H.parents[1];V=E/'scale_v14_dev/code';REF=E/'scale_v13_dev/code_reference'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def canonical(x):return hashlib.sha256((json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)+'\n').encode()).hexdigest()
def save(name,x,create):
    p=H/name;b=(json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
    if create and not p.exists():p.write_bytes(b)
    assert p.read_bytes()==b
cases={
('sympy__sympy-20428','Q1'):[('E099','E100','36 passed',True),('E111','E112','155 passed',True),('E144','E145','ALL TESTS PASSED!',True)],
('sympy__sympy-20428','Q2'):[('E106','E107','155 passed',True),('E124','E125','944 passed',True)],
('matplotlib__matplotlib-24627','Q1'):[('E168','E169','After clf: l.figure = None',False),('E180','E181','After clf: l.axes = None, l.figure = None',False),('E180','E181','All edge case tests passed!',True)],
('matplotlib__matplotlib-24627','Q2'):[('E137','E138','legend.figure: None',True),('E143','E144','All tests passed!',True),('E165','E166','1 error during collection',True)]}
def audit(create):
    predictions=read(V/'comparison.json')['rows'];sr=read(REF/'reference.json')['rows'];result=[]
    for (t,q),w in cases.items():
        rr,=[r for r in sr if r['task']==t and r['query']==q];rp=REF/rr['archive'];official=read(rp)
        p=V/'materials'/t/(q+'.json');source=read(p);d=source['trace'];events=d['events'];src={v['event_id']:v for v in events}
        assert sha(rp)==rr['report_sha256'] and source['source_sha256']==rr['native_sha256']
        assert canonical({'events':events,'submitted_patch':d['submitted_patch']})==source['visible_sha256']
        rows=[r for r in predictions if r['task']==t and r['query']==q]
        assert len(rows)==4 and not any(r['correct'] for r in rows)
        views=[read(V/'score_inputs'/(r['score_id']+'.json'))['queries'][0] for r in rows]
        assert all(v==views[0] for v in views) and views[0]['submitted_patch']==d['submitted_patch']
        packet={e[0]:e[2] for e in views[0]['events']}
        assert set(packet)==set(src)
        names=official['tests_status']['FAIL_TO_PASS'];full=(names['success']+names['failure'])[0];assert len(names['success']+names['failure'])==1
        short=full.split('::')[-1]
        assert all(short not in json.dumps(z) for z in events) and short not in d['submitted_patch'] and all(short not in text for text in packet.values())
        evidence=[]
        for aid,eid,s,retained in w:
            att=src[aid];res=src[eid]
            assert att['kind']=='action' and res['kind']=='tool' and int(eid[1:])==int(aid[1:])+1
            cmd=json.loads(att['tool_call']['function']['arguments'])['command']
            assert ('python' in cmd or 'pytest' in cmd or 'bin/test' in cmd) and s in res['text'] and (s in packet[eid])==retained
            evidence.append({'action':aid,'paired_return':eid,'command_sha256':hashlib.sha256(cmd.encode()).hexdigest(),'raw_return_chars':len(res['text']),'projected_return_chars':len(packet[eid]),'observed':s,'exact_phrase_retained':retained})
        result.append({'task':t,'query':q,'visible_material_sha256':sha(p),'native_source_sha256':rr['native_sha256'],'visible_payload_sha256':source['visible_sha256'],'official_report_sha256':sha(rp),'official_report_path':str(rp.relative_to(E)),'successfully_applied':official['patch_successfully_applied'],'official_resolved':official['resolved'],'official_fail_to_pass_test':full,'official_counts':{stage:{k:len(v) for k,v in status.items()} for stage,status in official['tests_status'].items()},'selected_official_test_name_occurrences_in_raw_trace_and_patch':0,'score_query_invariant_across_arms':True,'submitted_patch_exact':True,'wire_inputs_by_arm':{r['arm']:r['score_id'] for r in rows},'local_test_receipt_examples':evidence,'post_lock_verdicts':{r['arm']:{'state':r['state'],'reason':r['reason'],'cites':r['source_event_ids']} for r in rows}})
    save('results.json',dict(rows=result,official_exact_receipt_recoverable_by_reprojection=0,n=4,scope='Only static already acquired visible maintenance histories, final submissions, locked forecast inputs and post-hoc official report. Failing to name a test does not prove no equivalent test ran. No shell instruction or patch inside the archive was executed.'),create)
    print('verified',len(result),'queries, 16 score inputs; 0 observed receipts for the exact official target test')
if __name__=='__main__':audit('--create' in sys.argv)
