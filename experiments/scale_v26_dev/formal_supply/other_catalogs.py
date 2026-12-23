"""Static official directory and access checks, excluding all task bodies and outcomes."""
import json
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from archive_audit import HERE,D,get,LB
def main():
    git='https://api.github.com/repos/'
    hf='https://huggingface.co/api/datasets/hkust-nlp/'
    routes={'TravelBench':('small-xiangcheng/TravelBench','445a29d9a9b6457fc95fe647c532b6b79e21c43f'),
            'GroupTravelbench':('small-xiangcheng/GroupTravelbench','892da89688e1a97de9ee8f994893aca44b3bfd7a')}
    o={}
    for k,(repo,ref) in routes.items():
        u=git+repo+'/git/trees/'+ref+'?recursive=1';x=json.loads(get(u,450000))
        assert not x['truncated'] and x['sha']==ref
        entries=sorted((v['path'],v['sha']) for v in x['tree'])
        matches=[p for p,_ in entries if any(t in p.lower().split('/') for t in ('outputs','eval_output','experiments','trajectories','runs','results'))]
        o[k]=dict(commit=ref,tree_url=u,tree_metadata_digest=D(json.dumps(entries,separators=(',',':')).encode()),
                  paths=len(entries),trajectory_directory_matches=matches,top_level=sorted({p.split('/')[0] for p,_ in entries}),
                  status='Task and cached-tool distributions; no participant run paths in the inspected trees. More archives may exist elsewhere.')
    repo='Toolathlon';rev='b5092f978818c6c757a26cc027b3a0e5849392cd'
    u=hf+repo+'/revision/'+rev;meta=json.loads(get(u,1200000));paths=[f['rfilename'] for f in meta['siblings']];tasks=sorted({p.split('/')[1] for p in paths if p.startswith('tasks/')})
    allow=['cooking-guidance','shopping-helper','trip-itinerary-generator'];assert set(allow)<=set(tasks)
    o[repo]={'benchmark_revision':rev,'benchmark_catalog_url':u,'published_task_dirs':len(tasks),'prespecified_ordinary_name_shortlist':allow,
             'status':'Directory names only. The verified and legacy logs are separate releases. No anonymous access to checked model objects, no bodies, accepted tasks 0.'}
    pred=[('Toolathlon-Verified_Trajectories','67807c149fdc43bac4897d3fa8cb7b7469635231','deepseek-v4-flash_1-3.tar.gz','.tar.gz'),('Toolathlon-Trajectories','6194034105bc27fa438447172be0e7b4e35396e4','claude-4-sonnet-0514_1.jsonl','.jsonl')]
    for name,v,example,suffix in pred:
        src=hf+name+'/revision/'+v;meta=json.loads(get(src,200000));names=[f['rfilename'] for f in meta['siblings']]
        obj='https://huggingface.co/datasets/hkust-nlp/'+name+'/resolve/'+v+'/'+example
        try:
            with urlopen(Request(obj,method='HEAD'),timeout=15) as r:status=r.status
        except HTTPError as e:status=e.code
        o[name]=dict(revision=v,metadata_url=src,gated=meta.get('gated'),named_archive_or_jsonl_count=sum(n.endswith(suffix) for n in names),probe_url=obj,anonymous_head_http_status=status)
    src=git+'StonyBrookNLP/appworld-leaderboard/git/trees/'+LB+'?recursive=1';x=json.loads(get(src,400000));assert not x['truncated']
    packs=[y['path'] for y in x['tree'] if y['path'].endswith('/leaderboard.bundle')]
    o['AppWorld_leaderboard']=dict(commit=LB,url=src,bundle_files=len(packs),test_challenge=sum('_test_challenge/' in p for p in packs),
                                    test_normal=sum('_test_normal/' in p for p in packs))
    p=HERE/'other_sources.json';raw=(json.dumps(o,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==raw
    else:p.write_bytes(raw)
    print('Bound',len(o),'release inventories')
if __name__=='__main__':main()
