"""After source reading seal, isolate pair vs generation-format changes on all 72 endpoint cells."""
import sys
sys.dont_write_bytecode=True
from select_blind import *
def summarize():
    assert sha(HERE/'blind_readings.json')==load(HERE/'reading.lock.json')['readings_sha256']
    assert sha(RUN/'predictions.json')==load(RUN/'predictions.lock.json')['files'][str((RUN/'predictions.json').relative_to(REPO))]
    pairs=load(RUN/'selection.json')
    cells={}
    for r in load(RUN/'predictions.json')['rows']:
        cells.setdefault((r['task'],r['query'],r['endpoint']),{})[r['arm']]=r['state']
    out={}
    for label,a,b in [('whole','candidate','coverage'),('pair_only_ordinary','same_pair_generic','coverage'),
                      ('pair_only_structured','candidate','coverage_structured'),('format_on_coverage','coverage_structured','coverage'),
                      ('format_on_selected','candidate','same_pair_generic')]:
        out[label]={}
        for group,flag in [('pair_same',False),('pair_changed',True)]:
            selected=[v for k,v in cells.items() if (pairs[k[0]]['selected']!=pairs[k[0]]['coverage'])==flag]
            out[label][group]={'cells':len(selected),'technical_missing':sum(v[a] is None or v[b] is None for v in selected),
                               'binary_disagreements':sum((v[a]=='violated')!=(v[b]=='violated') for v in selected),
                               'exact_state_disagreements':sum(v[a]!=v[b] for v in selected)}
    return out
if __name__=='__main__':write(HERE/'full_grid.json',summarize())
