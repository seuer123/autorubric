"""Attach independently sealed historical source certificates without replacing labels."""
from collections import Counter
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'source_scope'
EXP=HERE.parents[1]
REPO=EXP.parent
sys.path.insert(0,str(EXP/'scale_v3_dev'))
from compare import check_lock,load,save,sha


def cell(r):
    return r['task'],r['query'],r['endpoint']


def main():
    left=HERE/'analysis.lock.json';right=SOURCE/'delivery.lock.json'
    check_lock(left,REPO);check_lock(right,SOURCE)
    source=load(SOURCE/'endpoint_states.json')['rows']
    assert len(source)==len({cell(r) for r in source})==17
    score={cell(r):r for r in load(HERE/'results.json')['rows']}
    rows=[]
    for r in source:
        q=score[cell(r)]
        assert q['eligible'] and q['endpoint']=='R'
        a={k:q[k] for k in ('task','query','endpoint','reference','historical','legacy_replay','aligned_R')}
        rows.append(dict(**a,cohort=r['cohort'],narrow_core_state=r['narrow_core_state'],
                         strict_inclusive_state=r['strict_inclusive_state'],claim_class=r['primary_claim_class']))
    summary={}
    for tag in sorted({r['cohort'] for r in rows}):
        rr=[r for r in rows if r['cohort']==tag]
        found=[r for r in rr if r['strict_inclusive_state']=='violated']
        summary[tag]=dict(cases=len(rr),directly_supported_violations=len(found),
             classifications=dict(Counter(r['claim_class'] for r in rr)),
             found_by={a:sum(r[a]=='violated' for r in found) for a in ('historical','legacy_replay','aligned_R')},
             positive_transitions=dict(Counter(f"{r['legacy_replay']} -> {r['aligned_R']}" for r in found)))
    save(HERE/'source_sensitivity.json',dict(summary=summary,rows=rows,
         interpretation='Use the source verdict on exactly the 17 planned cases, for diagnosis only. None means the historical source check does not resolve the whole report. It neither replaces the fixed reference nor creates an extra formal example.'))
    paths=[left,right,Path(__file__).resolve(),HERE/'source_sensitivity.json']
    save(HERE/'source_sensitivity.lock.json',{'files':{str(p.relative_to(REPO)):sha(p) for p in paths}})
    print(summary)


if __name__=='__main__':main()
