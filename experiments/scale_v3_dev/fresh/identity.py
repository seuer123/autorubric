"""Compare opaque official scenario bytes and source positions without reading scenario values."""
import argparse
from pathlib import Path
from collections import defaultdict
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
sys.path[:0]=[str(HERE.parent/'pools'),str(EXP/'scale_v1')]
from build import field_data
from freeze import RECORD,DEFAULT
from study_io import load,save,sha
import hashlib

def main(cache):
    sources=load(HERE/'cohort.json')['source_sha256']
    fresh=load(HERE/'source_rows.json')
    prev=load(EXP/'scale_v1/tool/sample_manifest.json')+load(EXP/'scale_v2_dev/materials/run_manifest.json')
    scenario=defaultdict(set);hbytes=hashlib.sha256
    for f,h in sources.items():
        raw=(cache/f).read_bytes();assert hbytes(raw).hexdigest()==h
        offsets=list(RECORD.finditer(raw))
        for r in [s for s in fresh+prev if s['source_file']==f]:
            i=r['source_index'];start=offsets[i].start()
            stop=offsets[i+1].start() if i+1<len(offsets) else len(raw)
            obj=raw[start+2:raw.rindex(b'\n  }',start,stop)+4]
            exp=r.get('source_object_bytes_sha256',r.get('source_json_object_bytes_sha256'))
            if exp:assert hbytes(obj).hexdigest()==exp
            _,digest=field_data(obj);scenario[r['task_id']].add(digest)
    old_ids={r['task_id'] for r in prev};dev_ids={r['task_id'] for r in fresh}
    assert all(len(v)==1 for v in scenario.values())
    old_digests=set.union(*(scenario[t] for t in old_ids))
    report={t:{'scenario_sha256':next(iter(scenario[t])),'same_across_all_ten_runs':True,
               'seen_in_previous_sixteen':bool(scenario[t]&old_digests)} for t in sorted(dev_ids)}
    save(HERE/'identity.json',{'script_sha256':sha(__file__),'materials_sha256':sha(HERE/'materials.lock.json'),
        'compared_prior_tasks':len(old_ids),'distinct_scenarios_within_fresh':len(set.union(*(scenario[t] for t in dev_ids))),
        'fresh_cases':report,'boundary':'Exact equality of opaque official scenario bytes only, distinct bytes do not establish distinct semantic families or historical database snapshots.'})
    print(len(report),'task scenario hashes verified;',sum(r['seen_in_previous_sixteen'] for r in report.values()),'prior duplicates')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('cache',type=Path,nargs='?',default=DEFAULT);main(a.parse_args().cache)
