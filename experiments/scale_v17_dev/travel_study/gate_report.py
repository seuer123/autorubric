from collections import Counter
from pathlib import Path
from select_support import HERE,P,load,save,h
def main():
    result=load(HERE/'selection.json');rows=[]
    for r in result['rows']:
        profile={}
        for s,ev in r['per_support_terminal_receipts'].items():
            profile[s]=sorted({t[0]+':'+t[1] for t,v,_ in ev if v=='applied'})
        combos={tuple(u['pair']):len(set(profile[u['pair'][0]])^set(profile[u['pair'][1]])) for u in r['options']}
        bs=tuple(r['strong_coverage']['pair'])
        rows.append({'task':r['task'],'applied_profiles':profile,'unique_applied_product_sets':len({tuple(v) for v in profile.values()}),
             'max_any_pair_difference_in_applied_product_sets':max(combos.values()),'strong_coverage_pair_difference':combos[bs],
             'strong_coverage_and_candidate':list(bs),'strong_coverage_is_max_for_weaker_witness_scope':combos[bs]==max(combos.values())})
    assert all(r['strong_coverage_is_max_for_weaker_witness_scope'] for r in rows)
    save(HERE/'witness_scope.json',{'source':h((HERE/'selection.json').read_bytes()),'rows':rows,
       'meaning':'Independent of the stronger receipt predicate, even treating an unobserved success solely as a difference in available product evidence, strong coverage already attains the maximum breadth difference on each of five tasks; unobserved is not a negative operational result.'})
if __name__=='__main__':main()
