"""Read-only replay, including signed inputs, locally constructed examples and mutation tests."""
import sys
sys.dont_write_bytecode=True
from diagnose import *
from test_checks import run

def main():
    lock=load(HERE/'delivery.lock.json')
    for n,h in lock['files'].items():assert digest(HERE/n)==h,n
    assert digest(HERE/'plan.json')==load(HERE/'plan.lock.json')['sha256']
    for p,h in PLAN['source_sha256'].items():assert digest(EXP/p)==h,p
    rows,sample,result=inspect_supports()
    assert rows==load(HERE/'pair_inventory.json')
    assert sample['rule']==load(HERE/'example.json')
    replay={'material':sample['material'],'pair':sample['pair'],'checked':result}
    assert replay==load(HERE/'example_sources.json')
    scope=inspect_scope();assert scope==load(HERE/'scope_11.json')
    assert gen_schema()==load(HERE/'schema.json')
    tests=run();assert tests==load(HERE/'tests.json')
    summary=load(HERE/'summary.json')
    assert (len(rows),len(scope),sum(r['qualifying_pairs'] for r in rows),sum(len(r['archived_field_checks']) for r in scope))==(18,11,7,46)
    assert summary['tasks_with_exact_contrast']==sum(bool(r['witnesses']) for r in rows)==1
    assert summary['scope_diagnostics']==Counter(r['diagnostic'] for r in scope)
    print(f'PASS; 18 tasks, 504 pairs, 7 qualifying, 11 scope cases, 46 field checks, {len(tests)} controls; zero endpoint scores.')
if __name__=='__main__':main()
