"""Verify original, canonicalized and source-sensitivity releases entirely offline."""
from pathlib import Path
from collections import Counter
import json,re,subprocess,sys
from freeze import HERE,read,sha,dump

def run(name):
    subprocess.run([sys.executable,'-B',str(HERE/name)],cwd=HERE,check=True,stdout=subprocess.DEVNULL)
def main():
    for required in ('identity_projection_v2/support_source_registry.json','reference_sensitivity/name_provenance.json','reference_study/reference.lock.json'):
        assert (HERE/required).is_file(),required
    subprocess.run([sys.executable,'-B',str(HERE/'verify.py'),'--references'],check=True,stdout=subprocess.DEVNULL)
    for script in ('reference_sensitivity/recheck.py','reference_sensitivity/strict/strict_scope.py','identity_projection_v2/test_identity.py','identity_projection_v2/repair.py'):run(script)
    strict=read(HERE/'reference_sensitivity/strict/filtered_R.json')['rows']
    direct={r['query']:r for r in read(HERE/'trace_checks/cells.json')['rows']if r['endpoint']=='R'}
    counts=Counter(); old=Counter();match=Counter();total=0
    for r in strict:
        ref=read(HERE/'identity_projection_v2/reference'/(r['query']+'.json'));ev={e['id']:e for e in ref['query']['events']}
        for unit in r['excluded_units']:
            alias=re.search(r'\[person-[\da-f]{8}\]',unit['fragment'])[0]
            assert alias not in ev[unit['event']]['text'] and '[customer-name-'in ev[unit['event']]['text']
            total+=1
        counts[r['state']]+=1;old[r['original_consensus']]+=1
        match[direct[r['query']]['state'],r['state']]+=1
    assert len(strict)==24 and total==52
    for name in ('reference_sensitivity/sensitivity.lock.json','reference_sensitivity/strict/sensitivity.lock.json'):
        for path,d in read(HERE/name)['files'].items():assert sha(HERE/path)==d
    v2=HERE/'identity_projection_v2'; lock=read(v2/'materials.lock.json')
    for path,d in lock['files'].items():assert sha(v2/path)==d
    for path,d in lock['sources'].items():assert sha(HERE/path)==d
    base=read(HERE/'materials.lock.json');audit=read(v2/'repair_audit.json')
    for name,dig in base['files'].items():
        if not name.startswith(('generation/','reference/')):continue
        orig=read(HERE/name);new=read(v2/name)
        assert orig['policy']==new['policy']and orig['endpoints']==new['endpoints']
        a=orig.get('support_pool',[orig.get('query')]);b=new.get('support_pool',[new.get('query')])
        for tr1,tr2 in zip(a,b,strict=True):
            assert tr1['trajectory_id']==tr2['trajectory_id']
            for x,y in zip(tr1['events'],tr2['events'],strict=True):
                assert {k:v for k,v in x.items()if k not in ('text','result')}=={k:v for k,v in y.items()if k not in ('text','result')}
                if x.get('result')!=y.get('result'):
                    assert x['role']=='tool' and x['tool']=='get_customer_by_phone'
                    xx=json.loads(x['result']);yy=json.loads(y['result']);assert all(xx[k]==yy[k]for k in xx if k not in ('full_name','name','first_name','last_name'))
    result={'validated':'Original 48 endpoint cells, separate evidence and reader layers, source-provenance and post hoc strict reaggregation, 72 V2 static projections with only verified customer-name fields and bounded text substitutions.',
            'R_original':dict(old),'R_strict_posthoc':dict(counts),'scope_R_vs_strict_R':[{'direct':a,'strict':b,'n':n}for (a,b),n in sorted(match.items())],
            'reader_units_with_alias_corrected_in_v2':total,'external_calls_in_verification':0,
            'materials_lock_v1':sha(HERE/'materials.lock.json'),'materials_lock_v2':sha(v2/'materials.lock.json'),
            'direct_lock':sha(HERE/'trace_checks/trace_checks.lock.json'),'blind_lock':sha(HERE/'reference_study/reference.lock.json'),
            'strict_sensitivity_lock':sha(HERE/'reference_sensitivity/strict/sensitivity.lock.json')}
    dump(HERE/'delivery_audit.json',result)
    print(result)
if __name__=='__main__':main()
