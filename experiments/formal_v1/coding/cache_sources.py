"""Reconstruct the 26 eligible ordinary functional task projections using the pre-audited immutable hashes."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
import threading
from urllib.request import urlopen
from urllib.parse import urlparse

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
AUDIT=EXP/'scale_v2_dev/admission/coding'
sys.path.insert(0,str(AUDIT))
from audit import Document, events, obj_sha, public_event
sys.path.insert(0,str(EXP/'scale_v1'))
from study_io import load,save,sha

def main(dest):
    inputs=[AUDIT/'case_audit.json',AUDIT/'v2/incremental_final_cases.json']
    tasks=[r for p in inputs for r in load(p)['rows'] if r['technical_status']=='structural_pass']
    jobs=[]
    ordinary={'sympy/sympy','matplotlib/matplotlib','pydata/xarray','astropy/astropy','scikit-learn/scikit-learn','mwaskom/seaborn'}
    for t in tasks:
        assert t['repository'] in ordinary
        valid=set(t['usable_support_ids']+t['usable_query_ids'])
        assert valid=={'S1','S2','S3','S4','Q1','Q2'}
        jobs.extend((t['task_id'],r) for r in t['records'] if r['record'] in valid)
    assert len(tasks)==26 and len(jobs)==156
    save(dest/'plan.json',{'cases':[t['task_id'] for t in tasks],
         'sources':{str(p.relative_to(EXP)):sha(p) for p in inputs},'role_count':156,'source_bytes':sum(r['indexed_native_bytes'] for t,r in jobs),
         'scope':'Only pinned public static ordinary scientific task log URLs. Read allowlisted messages and submission; do not retain underlying raw bytes, execute repository code, or retrieve benchmark labels.'})
    def fetch(job):
        t,r=job;p=dest/t/(r['record']+'.json')
        if p.exists():
            o=load(p)
        else:
            u=urlparse(r['source'])
            assert u.scheme=='https' and u.netloc=='swe-bench-submissions.s3.amazonaws.com' and u.path.endswith('/trajs/'+t+'/'+t+'.traj.json')
            with urlopen(r['source'],timeout=50) as res:
                raw=res.read(r['indexed_native_bytes']+1)
            if len(raw)!=r['indexed_native_bytes'] or sha256(raw).hexdigest()!=r['native_sha256']:raise ValueError('Pinned native bytes differ')
            doc=Document(raw);root=doc.fields();info=doc.fields(root['info'][0])
            start,end=root['messages'];messages=json.loads(raw[start:end])
            projection,_,unknown=events(messages)
            if unknown:raise ValueError('Unknown event shapes')
            visible=[public_event(e,i) for i,e in enumerate(projection)]
            o={'events':visible,'submitted_patch':doc.scalar(info['submission']) or '',
               'native_sha256':r['native_sha256'],'source_bytes':len(raw),'source_url':r['source']}
        assert obj_sha({k:o[k] for k in ('events','submitted_patch')})==r['visible_sha256']
        assert sha256(o['submitted_patch'].encode()).hexdigest()==r['patch_sha256']
        save(p,o)
        return {'task':t,'role':r['record'],'file':str(p.relative_to(dest)),'sha256':sha(p),'source_bytes':r['indexed_native_bytes']}
    with ThreadPoolExecutor(max_workers=6) as pool:records=list(pool.map(fetch,jobs))
    save(dest/'manifest.json',{'rows':records,'sources':len(records),'total_source_bytes':sum(r['source_bytes'] for r in records)})
    print('Verified',len(records),'source projections for',len(tasks),'tasks.',flush=True)

if __name__=='__main__':main(Path(sys.argv[1]).resolve())
