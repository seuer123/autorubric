"""Compare all 32 frozen bank-development decisions to independent references after scoring."""
import json
from pathlib import Path
import statistics
import sys

BANK=Path(__file__).resolve().parent
ROOT=BANK.parent
REPO=ROOT.parents[1]
sys.path.insert(0,str(ROOT.parent/'scale_v1'))
from study_io import load,save,sha
from paired_analysis import counts,rates,paired_delta

ARMS=('random','coverage','contrast_direct','contrast_source')


def checks(path, relative_to):
    for f,s in load(path)['files'].items():
        p=(relative_to/f).resolve()
        if not p.is_relative_to(relative_to) or sha(p)!=s:
            raise ValueError('Invalid archived file digest '+f)


def compare(pred, refs):
    per={};out={}
    for a in ARMS:
        groups={}
        for task,q in sorted(refs):
            groups.setdefault(task,[]).append((pred[task,q,a]['state'],refs[task,q]))
        task_counts={t:counts(c) for t,c in groups.items()}
        per[a]={t:rates(c) for t,c in task_counts.items()}
        total=counts([x for v in groups.values() for x in v])
        macro={}
        for k in rates(total):
            ns=[c[k] for c in per[a].values() if c[k] is not None]
            macro[k]=statistics.mean(ns) if ns else None
        out[a]={'counts':total,'task_macro':macro,'by_task':task_counts}
    contrasts={}
    for a,b in [('contrast_source','coverage'),('contrast_source','contrast_direct'),('contrast_source','random'),('contrast_direct','coverage')]:
        entry={}
        for k,sign,output,delta in [('miss_rate',-1,'miss_reduction',.05),('false_penalty_rate',1,'extra_false_penalty',.02)]:
            entry[output]=paired_delta(per[a],per[b],k,sign,'bank-source-paired|'+k,[delta])
        contrasts[a+'_vs_'+b]=entry
    return {'base_cells':len(refs),'task_count':len({t for t,q in refs}),'arms':out,'contrasts':contrasts}


def main():
    study=BANK/'study'
    checks(BANK/'materials.lock.json',BANK)
    checks(study/'predictions.lock.json',REPO)
    hashes={'prediction_lock':sha(study/'predictions.lock.json'),'generation_materials':sha(BANK/'materials.lock.json'),
            'shared_policy':sha(BANK/'retrieval/retrieval.lock.json'),'analysis_script':sha(Path(__file__)),
            'reference_1':sha(BANK/'reference/feasibility.json'),'reference_2':sha(BANK/'reference/second/labels.json')}
    tasks=load(BANK/'development.json')['tasks']
    natural={}
    for task in tasks:
        for q in load(BANK/'materials/scoring'/(task+'.json'))['queries']:
            natural[task,q['trajectory_id']]={e['id'] for e in q['events']}
    refs=load(BANK/'reference/feasibility.json')
    if refs['materials_lock_sha256']!=hashes['generation_materials']:raise ValueError('Natural reference and scored materials differ')
    first={(r['task'],r['query']):r['state'] for r in refs['rows']}
    second={(r['task_id'],r['trajectory_id']):r['state'] for r in load(BANK/'reference/second/labels.json')['rows']}
    if len(natural)!=8 or set(first)!=set(natural) or set(second)!=set(natural):
        raise ValueError('Unaligned natural reference/role grid')
    raw=load(study/'predictions.json')['rows']
    pred={(r['task'],r['query'],r['arm']):r for r in raw}
    if len(raw)!=32 or set(pred)!={(t,q,a) for t,q in natural for a in ARMS}:
        raise ValueError('Incorrect four-arm prediction grid')
    for (t,q,a),r in pred.items():
        if r['kind']!='natural' or r['endpoint']!='R' or not set(r['source_event_ids'])<=natural[t,q]:
            raise ValueError('Prediction has invalid natural event or endpoint')
    agreed={k:first[k] if first[k]==second[k] else 'unknown' for k in first}
    result={'primary':compare(pred,first),'shared_context_reader':compare(pred,second),
        'agreed_readings':compare(pred,agreed),'two_readers_identical':sum(first[k]==second[k] for k in first),
        'reader_differences':[{'task':k[0],'query':k[1],'primary':first[k],'secondary':second[k]} for k in sorted(first) if first[k]!=second[k]],
        'source_hashes':hashes,'scope':'Four research-development task IDs from another source. The fixed coverage baseline is unchanged. Count unknown/missing predictions of a reference violation as misses. Reports outside R do not establish accuracy on general banking knowledge. Independent model readings are not human or simulator gold.'}
    save(study/'reference_comparison.json',result)
    print(sha(study/'reference_comparison.json'))


if __name__=='__main__':main()
