"""Offline structural replay and explicit separation of model evidence from evaluator receipts."""
import gzip
import sys
from materials import HERE,EXP,prepare,rawhash
from run import ARMS,check,load,packed,key,sha

def packets():
    check('design'); prepare()
    gs=load(HERE/'gen_index.json')
    gp=[load(HERE/'gen_inputs'/(gs[arm]['hash']+'.json')) for arm in ARMS]
    for arm,packet in zip(ARMS,gp):
        assert key(packet)==gs[arm]['hash']
        assert len(packet['support'])==2
        assert packet['support']==[load(HERE/f'materials/generation/S{i}.json') for i in (1,2)]
    assert {k:v for k,v in gp[0].items() if k!='instruction'}=={k:v for k,v in gp[1].items() if k!='instruction'}
    q=load(HERE/'materials/scoring/Q1.json')
    native=gzip.decompress((EXP/'scale_v20_dev/code_reference/source_bytes/terminal_trajectory.gz').read_bytes())
    h=b'>>>>>  Final Patch   <<<<<\n\n'
    footer=b'\nFinal patch from '
    assert native.count(h)==1
    from_header=native.split(h,1)[1].rsplit(footer,1)[0]
    assert from_header==q['events'][0][2].encode()
    assert list(q['events'][0][:2])==['e001p','submitted patch'] and len(q['events'])==1
    for packet in gp+[q]:
        body=packed(packet)
        for marker in ('test_latex_Piecewise','FAIL_TO_PASS','test_pass_count','fail_count','Final patch from 20 candidates','KGCompass','test_output.txt'):assert marker not in body,marker
    if not (HERE/'predictions.lock.json').exists():return
    for stage in ('generation','score_inputs','predictions'):check(stage)
    si=load(HERE/'score_index.json')
    qs=[]
    for arm,item in si.items():
        p=load(HERE/'score_inputs'/(item['hash']+'.json'))
        assert p['queries']==[q] and key(p)==item['hash']
        gen=load(HERE/'gen_outputs'/(gs[arm]['hash']+'.json'))
        assert p['rubric']==gen['output']['criteria']
        assert all(0<len(r['rule'].split())<=120 for r in p['rubric'])
        qs.append({k:v for k,v in p.items() if k!='rubric'})
    assert len({key(q) for q in qs})<=1
    out=load(HERE/'predictions.json')['rows']
    assert len(out)==4 and {(r['arm'],r['endpoint']) for r in out}=={(a,e) for a in ARMS for e in ('functional_pass','reported_pass')}
    assert all(set(r['evidence'])<={'e001p'} for r in out)
    if (HERE/'delivery.lock.json').exists():check('delivery')
if __name__=='__main__':
    packets();print('OK: fixed supports, issue, native Q slice, rubric and four-cell packet grid')
