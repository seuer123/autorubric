"""Compare only after both paired-identity studies have sealed their outputs."""
from collections import Counter
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from statistics import mean
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
V7=EXP/'scale_v7_dev'
MAT=V7/'telecom_pilot'
OLD=V7/'telecom_validation'
NEWREF=HERE.parent/'telecom_identity/reference_study'
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import check_lock,load,save,sha
from paired_analysis import counts

spec=spec_from_file_location('original_paired_bootstrap',EXP/'formal_v1/tool/analyze.py')
formal=module_from_spec(spec);spec.loader.exec_module(formal)


def cell(r):
    return r['task'],r['query'],r['endpoint']


def index(rows,key,positions):
    d={key(r):r for r in rows}
    if len(d)!=len(rows) or set(d)!=positions:
        raise ValueError('Duplicate, absent or unexpected study position')
    return d


def analyze():
    locks={HERE/'predictions.lock.json':REPO,HERE/'evaluation_inputs.lock.json':REPO,
           OLD/'predictions.lock.json':REPO,MAT/'reference_study/reference.lock.json':REPO,
           NEWREF/'reference.lock.json':REPO,MAT/'trace_checks/trace_checks.lock.json':MAT,
           MAT/'reference_sensitivity/strict/sensitivity.lock.json':MAT}
    for path,base in locks.items():check_lock(path,base)
    arms=load(HERE/'protocol.json')['arm_labels']
    roster=load(MAT/'role_index.json')['tasks']
    groups={r['task_alias']:r['family'] for r in roster}
    grid={(t['task_alias'],q['blind_query_alias'],ep) for t in roster for q in t['reference'] for ep in ('C','R')}
    assert len(grid)==48 and len(groups)==12
    pos={(k,a) for k in grid for a in arms}
    def preds(path):
        return index(load(path)['rows'],lambda r:(cell(r),r['arm']),pos)
    old=preds(OLD/'predictions.json')
    fixed=preds(HERE/'predictions.json')
    def ref(path,subset=grid):
        return {k:r['state'] for k,r in index(load(path)['rows'],cell,subset).items()}
    refs={'original':ref(MAT/'reference_study/labels.json'),
          'source_anchored':ref(MAT/'trace_checks/cells.json'),
          'fresh_paired_readers':ref(NEWREF/'labels.json')}
    strictly_corrected=ref(MAT/'reference_sensitivity/strict/filtered_R.json',{k for k in grid if k[2]=='R'})
    refs['earlier_posthoc_strict']=refs['original']|strictly_corrected
    r1,r2=refs['original'],refs['fresh_paired_readers']
    refs['agreed_known']={k:v if v==r2[k] else 'unknown' for k,v in r1.items()}
    before_after={}
    changes=[]
    fields=load(HERE/'projection_differences.json')['changed_event_ids']
    for a in arms:
        group={}
        for ep in ('C','R','both'):
            rows=[(k,old[k,a],fixed[k,a]) for k in sorted(grid) if ep=='both' or k[2]==ep]
            get=lambda r:r['state']
            group[ep]=dict(positions=len(rows),
                state_transitions=dict(Counter(f'{get(v)} -> {get(w)}' for k,v,w in rows)),
                binary_violation_to_nonviolation=sum(get(v)=='violated' and get(w) not in ('violated',None) for k,v,w in rows),
                binary_nonviolation_to_violation=sum(get(v) not in ('violated',None) and get(w)=='violated' for k,v,w in rows),
                with_both_predictions=sum(get(v) is not None and get(w) is not None for k,v,w in rows))
            if ep!='both':
                for k,v,w in rows:
                    if get(v)==get(w):continue
                    change=dict(task=k[0],query=k[1],endpoint=k[2],arm=a,old=get(v),adjusted=get(w),
                        touches_old_modified_event=bool(set(v['source_event_ids'])&set(fields[k[1]])),
                        touches_adjusted_modified_event=bool(set(w['source_event_ids'])&set(fields[k[1]])),
                        references={name:r[k] for name,r in refs.items()})
                    changes.append(change)
        before_after[a]=group

    reports={}
    for name,labels in refs.items():
        views={}
        for ep in ('C','R','both'):
            relevant={k:v for k,v in labels.items() if ep=='both' or k[2]==ep}
            comparisons={}
            for a in arms:
                tasks=sorted(groups)
                paired={}
                for p,pred in [('before',old),('after',fixed)]:
                    paired[p]={t:counts([(pred[k,a]['state'],v) for k,v in sorted(relevant.items()) if k[0]==t]) for t in tasks}
                def signed(n,d,direction,harm):
                    deltas={t:direction*(paired['after'][t][n]-c[n])/c[d] for t,c in paired['before'].items() if c[d]}
                    uncertainty=formal.uncertainty(deltas,groups,harm)
                    return dict(point=mean(deltas.values()) if deltas else None,tasks=len(deltas),intervals=uncertainty)
                comparisons[a]=dict(
                    before=counts([(old[k,a]['state'],v) for k,v in relevant.items()]),
                    after=counts([(fixed[k,a]['state'],v) for k,v in relevant.items()]),
                    extra_false_penalty=signed('false_penalties','nonviolations',1,True),
                    miss_reduction=signed('misses','positives',-1,False))
            views[ep]=dict(reference=dict(Counter(relevant.values())),arms=comparisons)
        reports[name]=views
    ct={ep:dict(Counter(f'{r1[k]} -> {r2[k]}' for k in sorted(grid) if k[2]==ep)) for ep in ('C','R')}
    save(HERE/'analysis.json',dict(position_changes=before_after,
        instructions='Original scoring objective, model, judgments schema, rubrics, and role positions identical; corrected single-Query projection only. Historical and fresh calls differ in sampling and time. Reference views are supplemental and remain distinct.',
        reference_transitions=ct, reference_views=reports,changed_rows=changes,
        locks={str(p.relative_to(REPO)):sha(p) for p in locks}))
    deps=[HERE/'analysis.json',HERE/'projection_differences.json',HERE/'costs.json',Path(__file__).resolve(),*locks]
    save(HERE/'analysis.lock.json',{'files':{str(p.relative_to(REPO)):sha(p) for p in deps}})
    print('Joined both sealed 240-position forecasts and independent reference runs.')


if __name__=='__main__':
    analyze()
