"""Record git blob metadata for the two comparison releases; never execute or load their code."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json,subprocess
HERE=Path(__file__).resolve().parent
releases={'amazon_public_when_uploaded':('amazon-agi/tau2-bench-verified','9d0d5ae0a5a80007ec15083448350bb9f8f1cc00'),'sierra_v101':('sierra-research/tau2-bench','fc0055dc4e0a316c3f83133267fbd6faaa770992')}
def metadata(job):
    label,repo,rev,path=job
    url=f'https://api.github.com/repos/{repo}/contents/{path}?ref={rev}'
    response=json.loads(subprocess.check_output(['curl','--fail','--silent','--show-error','--location','--max-time','40','--proxy','http://127.0.0.1:1082',url]))
    allow={'db.json','tasks.json','policy.md','tools.py'}
    return label,{r['path']:{'sha1_git_blob':r['sha'],'bytes':r['size'],'metadata_url':url} for r in response if r['name'] in allow}
def main():
    out={label:{} for label in releases}
    work=[(label,repo,rev,path) for label,(repo,rev) in releases.items() for path in ('data/tau2/domains/airline','src/tau2/domains/airline')]
    with ThreadPoolExecutor(max_workers=4) as ex:
        for label,entries in ex.map(metadata,work):out[label].update(entries)
    a,b=out.values();assert set(a)==set(b)
    out['equal_git_objects']={p:a[p]['sha1_git_blob']==b[p]['sha1_git_blob'] for p in a}
    p=HERE/'release_objects.json';data=json.dumps(out,sort_keys=True,indent=2)+'\n'
    if not p.exists():p.write_text(data)
    assert p.read_text()==data
    print(out['equal_git_objects'])
if __name__=='__main__':main()
