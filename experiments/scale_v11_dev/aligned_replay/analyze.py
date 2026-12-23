"""Reproduce old and aligned performance on the same sealed four-arm task frame."""
from collections import Counter
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
TOOL=EXP/'formal_v1/tool'
OLDER=EXP/'scale_v10_dev/scope_crossover'
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import check_lock,load,save,sha,evaluate


def module(name,path):
    spec=spec_from_file_location(name,path);m=module_from_spec(spec);spec.loader.exec_module(m)
    return m


def cell(r):
    return r['task'],r['query'],r['endpoint']


def build():
    locks=[HERE/(s+'.lock.json') for s in ('method','evaluation_inputs','predictions')]
    locks.extend([TOOL/'study/predictions.lock.json',TOOL/'reference/study/reference.lock.json',
                  OLDER/'predictions.lock.json'])
    for p in locks:check_lock(p,REPO)
    plan=load(HERE/'protocol.json')
    arms=plan['arms'];pairs=[tuple(x) for x in plan['pairs']]
    roles=load(TOOL/'materials/role_index.json')['tasks']
    domains={r['task_alias']:r['source_task'].split('-')[1] for r in roles}
    fam={r['task_alias']:r['family'] for r in roles}
    grid={(r['task_alias'],q['blind_query_alias'],ep) for r in roles for q in r['reference'] for ep in ('C','R')}
    assert len(roles)==47 and len(grid)==188
    reference={cell(r):r for r in load(TOOL/'reference/study/labels.json')['rows']}
    assert reference.keys()==grid
    trial={(r['task'],r['query']) for r in load(OLDER/'score_index.json')}
    assert len(trial)==32
    preds={}
    for stage,src in [('original',TOOL/'study/predictions.json'),('aligned',HERE/'predictions.json')]:
        rows=load(src)['rows'];d={(cell(r),r['arm']):r for r in rows}
        assert len(rows)==len(d)==752 and d.keys()=={(x,a) for x in grid for a in arms}
        preds[stage]=d
    consensus={k:r['state'] for k,r in sorted(reference.items())}
    witnesses={cell(r):r['witness']['state'] for r in load(TOOL/'reference/source_checks.formal.json')['rows'] if r['witness']}
    assert witnesses.keys()<=grid
    comparison=('route_evidence','coverage')
    complete_aligned=set(fam)-{k[0] for k in grid
                               if any(preds['aligned'][k,a]['state'] is None for a in comparison)}
    reference_sets={'consensus':consensus,
                    'C':{k:v for k,v in consensus.items() if k[2]=='C'},
                    'R':{k:v for k,v in consensus.items() if k[2]=='R'},
                    'airline':{k:v for k,v in consensus.items() if domains[k[0]]=='airline'},
                    'retail':{k:v for k,v in consensus.items() if domains[k[0]]=='retail'},
                    'outside_previous_crossover':{k:v for k,v in consensus.items() if k[:2] not in trial},
                    'outside_previous_crossover_R':{k:v for k,v in consensus.items() if k[:2] not in trial and k[2]=='R'},
                    'complete_aligned':{k:v for k,v in consensus.items() if k[0] in complete_aligned},
                    'source_witness':witnesses}
    for read in ('first','second'):
        reference_sets['reader_'+read]={k:r['reader_states'].get(read) for k,r in reference.items()}
    report={stage:{group:evaluate(d,r,arms,pairs,'replay-'+stage+group) for group,r in reference_sets.items() if r}
            for stage,d in preds.items()}
    formal=module('original_uncertainty',TOOL/'analyze.py')
    sensitivity=module('original_missing_sensitivity',TOOL/'missing_sensitivity.py')
    new=preds['aligned'];old=preds['original']
    within={}
    for a in arms:
        names=('aligned','original')
        within[a]={}
        d={(k,t):preds[t][k,a] for k in grid for t in names}
        for group in ('consensus','C','R','outside_previous_crossover','outside_previous_crossover_R','source_witness'):
            r=reference_sets[group]
            if r:within[a][group]=evaluate(d,r,names,[names],'within-'+a+group)
    m=report['aligned']['consensus']['contrasts']['route_evidence_vs_coverage']
    intervals={name:formal.uncertainty(o['task_differences'],fam,name=='extra_false_penalty') for name,o in m.items()}
    dat=[(k,v,new[k,'route_evidence']['state'],new[k,'coverage']['state']) for k,v in consensus.items()]
    changed=[]
    for k,v in consensus.items():
        for a in arms:
            s=new[k,a]['state'];t=old[k,a]['state']
            if s!=t:
                changed.append(dict(task=k[0],query=k[1],endpoint=k[2],arm=a,reference=v,from_state=t,to_state=s,
                                    source=witnesses.get(k),previous_scope_crossover=k[:2] in trial))
    new_binary_disparities=[]
    for k,v in consensus.items():
        a,b=[new[k,a]['state'] for a in comparison]
        if (a=='violated')!=(b=='violated'):
            new_binary_disparities.append(dict(task=k[0],query=k[1],endpoint=k[2],candidate=a,coverage=b,
                                               reference=v,source=witnesses.get(k)))
    out=dict(analyses=report,within_arm_old_to_aligned=within,aligned_uncertainty=intervals,
             missing_bounds={k:sensitivity.bounds(dat,k) for k in ('miss','false')},
             complete_aligned_tasks=len(complete_aligned),baseline_rows_changed=changed,
             new_binary_disparities=new_binary_disparities,prior_scope_trial_queries=len(trial),
             reference=dict(Counter(consensus.values())),scope='Previously used published cohort. The changed question was centrally applied to all arms. No formal fresh-task promotion.')
    save(HERE/'results.json',out)
    deps=[*locks,HERE/'results.json',HERE/'costs.json',Path(__file__).resolve(),TOOL/'analyze.py',
          TOOL/'missing_sensitivity.py',TOOL/'reference/source_checks.formal.json',OLDER/'score_index.json']
    save(HERE/'analysis.lock.json',{'files':{str(p.relative_to(REPO)):sha(p) for p in deps}})
    print('Compared all 752 fixed grid positions, 47 task pairs, and the prior crossover exclusion.',flush=True)


if __name__=='__main__':build()
