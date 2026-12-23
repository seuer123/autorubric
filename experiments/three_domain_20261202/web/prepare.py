"""Freeze index-only sampling before fetching records. Never read reference data."""
import collections, csv, hashlib, json, os, pathlib, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
ROOT = pathlib.Path(__file__).resolve().parent
INDEX = ROOT.parents[1]/'revalidation_20261117/new_task_audit/sources'
def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n')
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    with open(INDEX/'arb_splits.csv') as f:
        tests = sorted([r['task_id'] for r in csv.DictReader(f) if r['benchmark']=='webarena' and r['split']=='test'],key=lambda s:int(s.split('.')[-1]))
    paths = json.loads((INDEX/'arb_cleaned_paths.json').read_text())
    by_task=collections.defaultdict(list)
    for p in paths['paths']:
        if p.startswith('cleaned/webarena/'): by_task[pathlib.Path(p).stem].append(p)
    tasks={t:dict(zip(['S1','S2','Q1','Q2'], sorted(by_task[t]))) for t in tests if len(by_task[t])==4}
    tasks=dict(list(tasks.items())[:2])
    protocol=dict(tasks=tasks,revision=paths['revision'],selection='First two numeric official WebArena test task IDs with four indexed paths; lexicographic fixed model path order = Support, Support, Query, Query. No reference label in selection, no replacement.',admission='All four complete visible records required. Exact goal and seed, semantic initial page + task-relevant objects consistent across roles, with replica and unseen state limitations reported. Neutral tasks only.', generation='Same task and two support observations to both arms; compare explicit strong task-aware rubric with an evidence- and scope-constrained version. Both frozen before viewing full Query.',judging='Same four-state judge sees both frozen rubrics and complete query projections, without role/model, reference or rewards. Four queries scored per arm. Assess expert success labels at whole trajectory grain only; disagreeing annotations or ambiguous labels flagged. Count unknown against available binary labels; report missing separately. Task is inferential unit; descriptive pilot only.', sources={p:sha(INDEX/p) for p in ['arb_splits.csv','arb_cleaned_paths.json']})
    out=ROOT/'selection.json'
    if out.exists() and json.loads(out.read_text())!=protocol: raise ValueError('selection changed')
    if not out.exists():write(out,protocol)
    def process(job):
        task,role,path=job
        url='https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/resolve/'+paths['revision']+'/'+quote(path,safe='/')
        name=task+'_'+role
        with tempfile.NamedTemporaryFile(prefix='web-record-') as f:
            command=['curl','--fail','--silent','--show-error','--location','--retry','2','--max-time','150','--output',f.name,url]
            download=subprocess.run(command, capture_output=True)
            if download.returncode:
                write(ROOT/'provenance'/(name+'.json'),dict(url=url,path=path,error=download.stderr.decode()[:1000],status='download_failed'))
                return (name,'failed')
            data=json.load(open(f.name))
            steps=[{k:s[k] for k in ('num','action','axtree','url','open_pages_urls','last_action_error') if k in s} for s in data['steps']]
            clean=dict(goal=data['goal'],seed=data.get('seed'),steps=steps)
            clean_path=ROOT/('support' if role.startswith('S') else 'query')/(name+'.json')
            write(clean_path,clean)
            write(ROOT/'provenance'/(name+'.json'),dict(status='complete',path=path,raw_sha256=sha(pathlib.Path(f.name)),raw_bytes=os.path.getsize(f.name),clean_sha256=sha(clean_path),step_count=len(steps),url=url,retained=list(steps[0].keys()),remaining_raw_file='discarded after allowlist projection'))
            return (name,len(steps), data['goal'])
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(process,[(t,r,p)for t,roles in tasks.items()for r,p in roles.items()]):print(result,flush=True)
if __name__=='__main__': main()
