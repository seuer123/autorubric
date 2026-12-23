"""Verify signed inputs, exact branch, independence geometry and full deterministic replay."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from study import HERE, coverage_chance, digest, json_text, load, main, zero_upper

def verify():
    lock=load(HERE/'delivery.lock.json')
    for name,checksum in lock['sha256'].items():
        assert digest(HERE/name)==checksum,name
    assert zero_upper(148)>.02>=zero_upper(149)
    assert zero_upper(0) is None and abs(zero_upper(1)-.95)<1e-12
    assert coverage_chance(148,1,149)==0
    assert coverage_chance(149,1,149)==1
    assert abs(coverage_chance(3,.5,2)-.5)<1e-12
    data=main()
    assert (HERE/'results.json').read_text()==json_text(data)
    studies=data['published_scenarios']
    for tag,ng,nh in [('formal47',37,40),('v6_old18',12,16),('v6_next12',11,11),('telecom12_primary',11,12)]:
        assert (studies[tag]['gain']['eligible'],studies[tag]['harm']['eligible'])==(ng,nh)
    assert studies['telecom12_source_R']['gain']['eligible']==0
    assert all(r['N_joint_normal'] is None for r in studies['telecom12_source_R']['power_scenarios'])
    geo=data['metadata_geometry']
    assert (geo['all_reserve']['groups'],geo['disjoint_reserve']['groups'])==(47,43)
    assert sum(geo['disjoint_reserve']['sizes'])==69
    print('PASS: input and delivery hashes, all paired resampling results, denominators, exact limits and metadata-only groups.')

if __name__=='__main__':
    verify()
