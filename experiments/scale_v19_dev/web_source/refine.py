"""Second, uniformly spaced metadata grid; no target case values used to locate windows."""
import argparse,json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from probe import HERE,SIZE,MIB,fetch,save,windows

def grid():
    return [((2*i+1)*SIZE//160//512*512,65536) for i in range(80)]
def main():
    p=argparse.ArgumentParser();p.add_argument('--proxy');args=p.parse_args()
    baseline=json.loads((HERE/'ranges.json').read_bytes())
    final=HERE/'refinement.json'
    if final.exists():raise SystemExit('Already recorded. Verify offline.')
    span=[(v['start'],v['requested_bytes']) for v in baseline['rows'] if not v['validated_range']]
    # Two errors from first grid, retried once, plus eighty new 64 KiB offsets.
    # If a new grid point coincides with a previous point, shift by 1/4 MiB inside its bin.
    old={v[0] for v in windows()}
    span.extend((o+(MIB//4 if o in old else 0),n) for o,n in grid())
    assert sum(n for _,n in span)+sum(r['requested_bytes'] for r in baseline['rows'])<=23*MIB
    with ThreadPoolExecutor(max_workers=12) as ex:rows=list(ex.map(lambda s:fetch(s,HERE/'headers',args.proxy),span))
    save(final,{'scope':'one retry for each failed first-grid window, then 80 equally spaced 64 KiB windows with deterministic collision offset','rows':rows})
    allrows=baseline['rows']+rows
    groups={h['task'] for r in allrows for h in r.get('headers',[])}
    print(len(rows),sum(r['validated_range'] for r in rows),len(groups),sum(r['received_bytes'] for r in allrows),[h for r in allrows for h in r.get('headers',[]) if h['task']=='Allrecipes--0'])
if __name__=='__main__':main()
