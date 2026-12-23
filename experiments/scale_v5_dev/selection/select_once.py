"""Freeze first; then apply the selector to Support packets only."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import sys
import time
from selector import pick
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1];REPO=EXP.parent;BASE=EXP/'scale_v3_dev/next_cohort';OLD=BASE/'study'
sys.path.insert(0,str(EXP/'scale_v1'))
from study_io import load,save,sha,packed
from select_pairs import choose
def lock(name,files):save(HERE/name,{'files':{str(p.relative_to(REPO)):sha(p) for p in sorted(set(files))}})
def verify(name):
    assert all(sha(REPO/p)==h for p,h in load(HERE/name)['files'].items())
def main(stage):
    tasks=[r['task_id'] for r in load(BASE/'split.lock.json')['selection']];assert len(tasks)==18
    if stage=='freeze':
        files=[HERE/'protocol.json',HERE/'selector.py',HERE/'test_synthetic.py',Path(__file__),BASE/'materials.lock.json',BASE/'split.lock.json',EXP/'scale_v1/select_pairs.py',REPO/'lab/coding_method.py',OLD/'selection.json',*[BASE/'generation'/f'{t}.json' for t in tasks]]
        lock('selector.lock.json',files);print('selector',sha(HERE/'selector.lock.json'));return
    verify('selector.lock.json');prior=load(OLD/'selection.json');rows=[]
    for t in tasks:
        gen=load(BASE/'generation'/f'{t}.json');pool=gen['support_pool'];assert len(pool)==8 and len(packed(pool).encode())<=2000000
        ids={x['trajectory_id']:x for x in pool}
        start=time.process_time_ns();control=choose(t,pool);baseline_ns=time.process_time_ns()-start
        assert control['coverage']==prior[t]['coverage'] and control['random']==prior[t]['random']
        start=time.process_time_ns();r=pick(gen,control['coverage']);selector_ns=time.process_time_ns()-start
        timing=HERE/'timing'/f'{t}.json'
        if not timing.exists():save(timing,{'original_baseline_and_coverage_cpu_ns':baseline_ns,'new_route_selector_incremental_cpu_ns':selector_ns})
        selected=r['selected'];matches=[]
        for arm,k in [('coverage','coverage'),('random','random'),('grounded_direct','grounded')]:
            if set(prior[t][k])==set(selected):
                matches.append(arm)
                if len(matches)==1:selected=prior[t][k]
        for w in r['selected_witnesses']:
            for side,ID in [('left',min(selected)),('right',max(selected))]:
                assert set(w[side]['events'])<={e['id'] for e in ids[ID]['events']}
                w[side]['trajectory_id']=ID
        rows.append({**r,'task':t,'selected':selected,'matches_historical_arms':matches,'coverage_pair':control['coverage'],'random_pair':control['random'],'grounded_direct_pair':prior[t]['grounded'],'support_only':True,'pool_count':len(pool),'bytes':len(packed(pool).encode()),'time':load(timing)})
    N=len(rows);strong=sum(r['selected_score'][0] for r in rows)
    summary={'tasks':N,'source_candidates':N*8,'candidate_pairs':N*28,'changed_vs_coverage':sum('coverage' not in r['matches_historical_arms'] for r in rows),'changed_vs_random':sum('random' not in r['matches_historical_arms'] for r in rows),'changed_vs_grounded_direct':sum('grounded_direct' not in r['matches_historical_arms'] for r in rows),'identical_to_any_historical_generic_pair':sum(bool(r['matches_historical_arms']) for r in rows),'selected_with_strong_evidence':strong,'coverage_with_strong_evidence':sum(r['coverage_score'][0] for r in rows),'selected_strong_exact_object':sum(r['selected_score'][0] and r['selected_score'][1] for r in rows),'coverage_strong_exact_object':sum(r['coverage_score'][0] and r['coverage_score'][1] for r in rows),'selected_best_types':dict(Counter(r['selected_witnesses'][0]['kind'] if r['selected_score'][0] else 'no_strong_support_contrast' for r in rows)),'any_strong_candidate_pairs_total':sum(r['strong_candidate_pairs'] for r in rows),'incremental_selection_cpu_ns':sum(r['time']['new_route_selector_incremental_cpu_ns'] for r in rows),'upstream_coverage_cpu_ns':sum(r['time']['original_baseline_and_coverage_cpu_ns'] for r in rows)}
    save(HERE/'selection.json',{'summary':summary,'rows':rows});lock('selection.lock.json',[HERE/'selector.lock.json',HERE/'selection.json',*sorted((HERE/'timing').glob('*.json'))])
    print(summary);print('selection',sha(HERE/'selection.lock.json'))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['freeze','apply']);main(p.parse_args().stage)
