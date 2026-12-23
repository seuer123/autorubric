"""Compare the full 18-task factorial development study after sealing its predictions."""
from collections import Counter
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
MAT=EXP/'scale_v3_dev/next_cohort'
TOOL=EXP/'formal_v1/tool'
sys.path.insert(0,str(MAT.parent))
import compare
from compare import check_lock,load,save,sha,evaluate


def module(name,path):
    spec=spec_from_file_location(name,path)
    result=module_from_spec(spec);spec.loader.exec_module(result)
    return result


def analyze():
    locks={HERE/(s+'.lock.json'):REPO for s in ('proposal','design','generation','evaluation_inputs','predictions')}
    field=EXP/'scale_v6_dev/field_audit'
    locks[field/'delivery.lock.json']=field
    for p,root in locks.items():check_lock(p,root)
    plan=load(HERE/'protocol.json')
    arms,pairs=plan['arms'],plan['comparisons']
    families={r['task_id']:r['family_id'] for r in load(MAT/'split.lock.json')['selection']}
    compare.FRESH=MAT
    events,policy=compare.grid(MAT/'scoring')
    pred=compare.prediction(HERE,events,arms)
    assert len(events)==72 and len(pred)==360
    ref={k:compare.fresh_ref(k,events,policy) for k in ('primary','repeat')}
    refs={**ref,'agreement':{k:v if v==ref['repeat'][k] else 'unknown' for k,v in ref['primary'].items()}}
    refs['source_witness']={(r['task'],q['query_id'],e):q['endpoint'][e] for r in load(field/'fields.json')
                            for q in r['queries'] for e in ('C','R') if q['endpoint'][e]}
    full=ref['primary']
    joint={k[0] for k in full}-{k[0] for k in full if any(pred[k,a]['state'] is None for a in ('candidate','coverage'))}
    refs['complete_paired']={k:v for k,v in full.items() if k[0] in joint}
    analyses={name:{ep:evaluate(pred,{k:v for k,v in lab.items() if ep=='all' or k[2]==ep},arms,pairs,
                                'v9-'+name+ep) for ep in ('all','C','R') if any(ep=='all' or k[2]==ep for k in lab)}
              for name,lab in refs.items()}
    formal=module('historical_uncertainty',TOOL/'analyze.py')
    primary=analyses['primary']['all']['contrasts']
    detail={match:{h:formal.uncertainty(r['task_differences'],families,h=='extra_false_penalty')
                   for h,r in d.items()} for match,d in primary.items()}
    def match(a,b,m):
        return primary[a+'_vs_'+b][m]['point']
    point=match('candidate','coverage','miss_reduction')
    harm=match('candidate','coverage','extra_false_penalty')
    paired=[match('candidate',b,'miss_reduction') for b in ('same_pair_generic','coverage_structured')]
    ok=point is not None and point>=.05 and harm is not None and harm<=.02 and all(x is not None and x>0 for x in paired)
    changes=[]
    for k in sorted(full):
        a,b=(pred[k,n]['state'] for n in ('candidate','coverage'))
        if a!=b:
            changes.append(dict(task=k[0],query=k[1],endpoint=k[2],candidate=a,coverage=b,reference=full[k],
                                source_witness=refs['source_witness'].get(k)))
    compiled=load(HERE/'rubrics.json')
    have_support=Counter()
    for t,m in compiled.items():
        for a in ('candidate','coverage_structured'):
            for r in (m[a]['provenance'] or []):
                have_support[a+'_compiled']+=1
                have_support[a+'_has_both_examples']+=sum(bool(events) for events in r['examples'].values())==2
    sel=load(HERE/'selection.json')
    result=dict(analyses=analyses,primary_uncertainty=detail,primary_technical_pairs=len(joint),
                development_numeric_only=ok,selected_pair_differs=sum(r['selected']!=r['coverage'] for r in sel.values()),
                structured_provenance=dict(have_support),changed_cells=changes,
                qualification='This is development on previously used cases. A positive numeric gate additionally needs independent source evidence before advancing. R scope wording aligned for all arms, not used to retrospectively change prior reference.',
                bound={str(p.relative_to(REPO)):sha(p) for p in [*locks,Path(__file__).resolve(),TOOL/'analyze.py',
                       MAT/'reference/primary/labels.json',MAT/'reference/repeat/labels.json']})
    save(HERE/'results.json',result)
    save(HERE/'analysis.lock.json',{'files':{**result['bound'],str((HERE/'results.json').relative_to(REPO)):sha(HERE/'results.json')}})
    print('Aligned five-arm comparison sealed.',flush=True)


if __name__=='__main__':analyze()
