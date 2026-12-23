"""Time Support-only selection including extraction separately from file I/O."""
from itertools import combinations
import json,time
from pathlib import Path
from statistics import median
from zipfile import ZipFile

import sys
import material as mat
HERE=mat.HERE
sys.path.insert(0,str(mat.EXP/"scale_v1"))
from select_pairs import choose
from support_branches import analyze_support,rank
from study_io import load,save

def benchmark():
    g,_,_,allowed=mat.assets()
    frozen=load(HERE/'selection.json');counts={}
    for task in mat.TASKS:
        blobs=[]
        for item in g[task]['shots']:
            if item['role']!='S':continue
            with ZipFile(mat.CACHE/f"submission-{item['submission']}.zip") as z: b=z.read(item['source_member'])
            assert mat.digest(b)==item['source_member_sha256'];blobs.append(b)
        alias='t'+task.split('-')[0]
        proj=load(HERE/'generation'/(alias+'.json'))['support_pool']
        measurements=[]
        for _ in range(7):
            start=time.process_time_ns();pairs={};pool=[]
            for i,b in enumerate(blobs,1):
                events,pairs[f'S{i}']=analyze_support(b,allowed)
                pool.append({'trajectory_id':f'S{i}','events':events})
            extraction=time.process_time_ns()-start
            tic=time.process_time_ns();baseline=choose(task,pool)
            base_ns=time.process_time_ns()-tic;coverage=baseline['coverage']
            tic=time.process_time_ns()
            opts=[(list(x),rank(x,pairs)) for x in combinations(pairs,2)]
            top=max(opts,key=lambda x:len(x[1]))
            selected=top[0] if len(top[1])>len(rank(coverage,pairs)) else coverage
            extension=time.process_time_ns()-tic
            assert selected==frozen[task]['broad'] and baseline['random']==frozen[task]['random']
            tic=time.process_time_ns();n=mat.choose_evidence(proj,coverage)
            narrow=time.process_time_ns()-tic;assert n==frozen[task]['narrow']
            measurements.append({'public_trace_extraction_shared_with_historical_coverage':extraction,'v1_choose_all_selectors':base_ns,
                                 'incremental_broad_ranking':extension,'incremental_narrow_features_and_ranking':narrow,
                                 'historical_broad_total_including_shared_extraction':extraction+base_ns+extension})
        counts[alias]={'trials':measurements,'medians_ns':{k:median(x[k] for x in measurements) for k in measurements[0]}}
    return {'clock':'CPU process_time_ns, warm offline cache. Seven repetitions with independent recomputation. Archive download and decompression excluded; no model calls and no Query. Raw-source public extraction cost shared with coverage. Narrow feature/ranking consumes an already deidentified event view; excludes deidentification and JSON file reads.',
            'rows':counts}

if __name__=='__main__':
    result=benchmark();out=HERE/'selector_cost.json'
    if not out.exists():save(out,result)
    print(json.dumps({k:r['medians_ns'] for k,r in result['rows'].items()},indent=2))
