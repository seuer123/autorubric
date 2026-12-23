"""Compare the paired scopes and their controls on the frozen, error-enriched roster."""
from collections import Counter
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
TOOL=EXP/'formal_v1/tool'
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import check_lock,load,save,sha
from paired_analysis import counts


def cell(r):
    return r['task'],r['query'],r['endpoint']


def analyze():
    locks=[HERE/(s+'.lock.json') for s in ('method','evaluation_inputs','predictions')]
    locks.extend([TOOL/'study/predictions.lock.json',TOOL/'reference/study/reference.lock.json'])
    for p in locks:check_lock(p,REPO)
    entries=load(HERE/'score_index.json')
    frame={(r['task'],r['query'],ep):(r,r['tags'][ep]) for r in entries for ep in ('C','R')}
    assert len(frame)==2*len(entries)
    arms=load(HERE/'protocol.json')['arms']
    origin={cell(r):r for r in load(TOOL/'study/predictions.json')['rows'] if r['arm']=='coverage'}
    reference={cell(r):r['state'] for r in load(TOOL/'reference/study/labels.json')['rows']}
    predictions=load(HERE/'predictions.json')['rows']
    forecasts={(cell(r),r['arm']):r for r in predictions}
    assert len(predictions)==len(forecasts) and forecasts.keys()=={(k,a) for k in frame for a in arms}
    joined=[]
    for k,(index,tag) in sorted(frame.items()):
        both={a:forecasts[k,a]['state'] for a in arms}
        row=dict(task=k[0],query=k[1],endpoint=k[2],stratum=tag,eligible=index['original_score_id'] is not None,
                 reference=reference[k],historical=origin[k]['state'],**both)
        assert all(set(forecasts[k,a]['source_event_ids'])<=set(index['event_lookup'].values()) for a in arms)
        row['historical_score_packet_sha256']=sha(TOOL/'study/score_inputs'/(index['original_score_id']+'.json')) if row['eligible'] else None
        joined.append(row)
    def summarise(r):
        have=[x for x in r if x['eligible']]
        comparisons={}
        for a,b in [('aligned_R','legacy_replay'),('legacy_replay','historical'),('aligned_R','historical')]:
            paired=[x for x in have if x[a] is not None and x[b] is not None]
            changes=Counter(f"{x[b]} -> {x[a]}" for x in paired)
            comparisons[a+'_vs_'+b]=dict(pairs=len(paired),one_side_missing=len(have)-len(paired),
                reference_positive_caught_in_candidate_only=sum(x['reference']=='violated' and x[a]=='violated' and x[b]!='violated' for x in paired),
                reference_positive_caught_in_comparator_only=sum(x['reference']=='violated' and x[a]!='violated' and x[b]=='violated' for x in paired),
                reference_negative_flagged_in_candidate_only=sum(x['reference'] in ('satisfied','not_applicable') and x[a]=='violated' and x[b]!='violated' for x in paired),
                reference_negative_flagged_in_comparator_only=sum(x['reference'] in ('satisfied','not_applicable') and x[a]!='violated' and x[b]=='violated' for x in paired),
                transitions=dict(changes))
        return dict(planned=len(r),eligible=len(have),missing_archival=len(r)-len(have),
                    refs=dict(Counter(x['reference'] for x in have)),
                    methods={a:counts([(x[a],x['reference']) for x in have]) for a in ('historical',*arms)},contrasts=comparisons)
    report={}
    for ep in ('C','R','both'):
        candidates=[r for r in joined if ep=='both' or r['endpoint']==ep]
        report[ep]={'all':summarise(candidates)}
        for tag in sorted({r['stratum'] for r in candidates}):
            report[ep][tag]=summarise([r for r in candidates if r['stratum']==tag])
    save(HERE/'results.json',dict(frame=report,rows=joined,
         scope='Error-enriched historical diagnostic. The archived rubric and complete single execution are held fixed; the original scoring endpoint text was replayed in fresh calls. Other factors are shared. Labels do not establish causal truth for linguistically ambiguous cases.'))
    libfiles=[*locks,HERE/'results.json',Path(__file__).resolve(),HERE/'costs.json']
    save(HERE/'analysis.lock.json',{'files':{str(p.relative_to(REPO)):sha(p) for p in libfiles}})
    print('Verified and compared',len(joined),'paired endpoint positions.',flush=True)


if __name__=='__main__':analyze()
