"""Offline integrity and result check. Reads complete saved visible observations."""
import json, pathlib
from freeze import ROOT,sha
def load(path): return json.loads(path.read_text())
def main():
    roles=load(ROOT/'selection.json')['tasks'];freeze=load(ROOT/'freeze.json')
    lock=load(ROOT/'judge_lock.json');tests=load(ROOT/'admission.json');c=load(ROOT/'comparison.json')
    assert lock['blind_verdicts_sha256']==sha(ROOT/'blind_verdicts.json')==c['judge_sha256']
    assert lock['freeze_sha256']==sha(ROOT/'freeze.json')
    for name,digest in lock['packet_digests'].items():assert digest==sha(ROOT/'blind'/name)
    total=0;size=0
    for tid,models in roles.items():
        assert sha(ROOT/f'{tid}_rubrics.json')==freeze['rubric_hashes'][tid]
        for r in models:
            fname=f'{tid}_{r}.json';side='query' if r[0]=='Q' else 'support'
            file=ROOT/side/fname; steps=load(file)['steps']; provenance=load(ROOT/'provenance'/fname)
            assert sha(file)==tests[tid]['rows'][r]['visible_projection_sha256']==provenance['clean_sha256']
            assert len(steps)==provenance['step_count'] and [s['num']for s in steps]==list(range(len(steps)))
            assert all(set(s)<=set(['num','action','axtree','url','open_pages_urls','last_action_error'])for s in steps)
            assert provenance['path']==models[r]
            total+=len(steps);size+=provenance['raw_bytes']
    from compare import main as rejoin
    rejoin()
    print(json.dumps(dict(task_count=len(roles),trajectories=sum(map(len,roles.values())),steps=total,source_bytes=size,matched_archive=True)))
if __name__=='__main__':main()
