"""Local, read-only adapter to the bank of public, already-screened WebArena archive views."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1];V1=EXP/'scale_v1'
SOURCE=EXP/'scale_v13_dev/web_intake';OLD=EXP/'scale_v11_dev/web_transfer'
sys.path.insert(0,str(V1))
from study_io import load as read,save,sha,packed,key
ROLES=('S1','S2','S3','Q1')
CSV=EXP/'revalidation_20261117/new_task_audit/restricted_reference/arb_annotations.csv'
CSVHASH='155be0e6530d190c14a056f0195aaafa081c2a45a36e8f72b922c9fdc6838367'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def load(path):
    path=Path(path)
    if path.is_relative_to(HERE/'visible'):
        task=path.parent.name;role=path.stem
        assert role in ROLES and task in ('webarena.144','webarena.414','webarena.491')
        if role=='Q1':assert (HERE/'generation.lock.json').is_file()
        kind='query' if role=='Q1' else 'support'
        p=SOURCE/kind/task/(role+'.json')
        binding=read(SOURCE/kind/'materials.json')['tasks'][task]
        rec,=[r for r in binding if r['role']==role]
        assert p==SOURCE/rec['path'] and sha(p)==rec['sha256']
        return read(p)
    return read(path)
def seal(name,files):
    p=HERE/name
    if name=='design.lock.json':files=files+[HERE/'source_binding.lock.json',OLD/'execute.py',HERE/'obtain.py',HERE/'freeze.py',HERE/'analysis_plan.json']
    save(p,{'files':{str(p.relative_to(EXP)):sha(p) for p in sorted(set(files))}})
def verify(name):
    for n,x in read(HERE/name)['files'].items():
        p=EXP/n;need(sha(p)==x,n)
