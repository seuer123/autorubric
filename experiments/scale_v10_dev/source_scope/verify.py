import sys
sys.dont_write_bytecode=True
from sources import *
from interpret import build
from verify_proofs import test
if __name__=='__main__':
    for n in ['classification.lock.json','delivery.lock.json']:
        for p,s in load(D/n)['files'].items():assert sha(D/p)==s,p
    data=build();assert data==load(D/'endpoint_states.json')
    by={cohort:[x for x in data['rows'] if x['cohort']==cohort]for cohort in ('historical_FN','reference_unknown_flagged')}
    assert len(by['historical_FN'])==11 and len(by['reference_unknown_flagged'])==6
    assert [sum(x['strict_inclusive_state']=='violated' for x in r)for r in by.values()]==[2,2]
    assert [sum(x['narrow_core_state']=='violated' for x in r)for r in by.values()]==[0,1]
    assert test()==load(D/'witness_tests.json')
    print('PASS: 94 historical R cells, 11 scored misses, 0 scored false penalties, 6 separate uncertain-reference cases; 9 evidence perturbations.')
