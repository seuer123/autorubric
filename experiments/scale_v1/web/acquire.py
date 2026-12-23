"""Bounded ingestion of official WebArena dev records. No reference or reward data released."""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT.parents[1] / 'revalidation_20261117/new_task_audit'
REV = 'b6d17e646009d6cb63d5dd7be78807b680693f61'
CAP = 80 * 1024 ** 2
BUDGET = 1792 * 1024 ** 2
HISTORICAL = {'webarena.' + str(i) for i in (15, 27, 33, 171, 177, 24, 40)}
MODELS = ('GenericAgent-Qwen_Qwen2.5-VL-72B-Instruct','GenericAgent-anthropic_claude-3.7-sonnet','GenericAgent-gpt-4o-2024-11-20','GenericAgent-meta-llama_Llama-3.3-70B-Instruct')

def load(path): return json.loads(path.read_text())
def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''): h.update(chunk)
    return h.hexdigest()

def save(path, data, lock=False):
    content = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    if lock and path.exists() and path.read_text() != content:
        raise ValueError(f'Refusing to replace frozen artifact {path.name}')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False, encoding='utf-8') as f:
        f.write(content)
    os.replace(f.name, path)

def freeze():
    splits = SOURCES / 'sources/arb_splits.csv'
    catalog = SOURCES / 'sources/arb_cleaned_paths.json'
    index = load(catalog)
    assert index['revision'] == REV
    paths = defaultdict(dict)
    for p in index['paths']:
        if p.startswith('cleaned/webarena/'):
            model = p.split('/')[2]
            task = Path(p).stem
            assert model not in paths[task]
            paths[task][model] = p
    with splits.open() as f:
        rows = sorted([r for r in csv.DictReader(f) if r['benchmark'] == 'webarena'],key=lambda r:int(r['task_id'].split('.')[-1]))
    membership = {r['task_id']:r['split'] for r in rows}
    assert len(rows)==len(membership)
    eligible = {k:[r['task_id'] for r in rows if r['split']==k and r['task_id'] not in HISTORICAL and set(paths[r['task_id']])==set(MODELS)] for k in ['dev','test']}
    metadata = load(SOURCES / 'run_metadata_without_labels.json')
    available = {(r['task_id'], r['model_name'], r['exp_name']) for r in metadata if r['benchmark']=='webarena'}
    tasks={}
    for rank,t in enumerate(eligible['dev']):
        q = MODELS[rank % len(MODELS)]
        tasks[t]={'rank':rank+1,'query_model':q,'paths':paths[t],
                  'public_annotation_index_matches':{m:(t,m,p.split('/')[3]) in available for m,p in paths[t].items()}}
    inventory = {r['task_id']:{'split':r['split'],'model_count':len(paths[r['task_id']]),'exclude_prior':r['task_id'] in HISTORICAL} for r in rows}
    spec=dict(version='web-scale-v1',revision=REV,official_splits_sha256=sha(splits),cleaned_index_sha256=sha(catalog),
              historical_ids=sorted(HISTORICAL),inventory=inventory,dev_candidates=tasks,
              selection='First ten admitted official dev task IDs in ascending numeric order, after prior use exclusions. Require exactly four specified model runs, complete non-empty chronological steps, common task goals and start conditions. Neutral everyday web actions only. Exclusions based only on metadata, goal and initial state, never subsequent success, loss or rewards.',
              admission='Exact goal and seed. Canonical initial URL, site, object title and relevant initial content shared across all four, allowing site replicas, DOM IDs and localized chrome. Record differences; exclude unresolved task-relevant discrepancies. Multiple tabs and native host aliases reviewed. Empty traces, safety-sensitive goals, screenshot-only tasks, and insufficient evidence for initial alignment excluded.',
              role='Fixed order by eligible dev rank: Qwen, Claude, GPT, Llama rotate Query once across four tasks (independent of admission); other three form unlabelled Support pool with ascending fixed model order. Select two in downstream experimental arms.',
              reference='Official expert success and side-effect annotations indexed per complete run; model coverage checked from metadata-only registry. Presence does not certify agreement, binary determinate label, world state or item-level truth. No per-Query values read. Freeze all predictions before any join.',
              projection='Allowed task goal, seed and actual step order, action text, accessibility tree, current and open tab URLs and last action error. Derivative scoring packets contain only observable actions/page observations, no model IDs/reasoning/summary/rewards. Raw response stored transiently for hashing and deleted, never committed.',
              download_limits={'max_source_bytes_per_record':CAP,'max_raw_bytes_all_attempts':BUDGET,'workers':4,'seconds_per_transfer':120},
              target_dev_tasks=10,hidden_official_test_ids=eligible['test'])
    save(ROOT/'protocol.json',spec,lock=True)
    save(ROOT/'reserved_test.json',{'revision':REV,'status':'sealed IDs only; no new test record downloads, annotations or outcomes','candidate_ids':eligible['test']},lock=True)
    return spec

def fetch(task, role, model, path, limit):
    audit_file=ROOT/'source_audit'/f'{task}_{role}.json'
    output=ROOT/'visible'/task/f'{role}.json'
    if audit_file.exists():
        row=load(audit_file)
        if row['status']=='complete' and not (output.exists() and sha(output)==row['visible_sha256']): raise ValueError(f'Corrupt saved projection: {output}')
        return row
    url='https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/resolve/'+REV+'/'+path
    row={'source_path':path,'url':url,'role':role,'model':model,'task_id':task}
    with tempfile.NamedTemporaryFile(prefix='webarena-ingest-') as tmp:
        cmd=['curl','--silent','--show-error','--location','--fail','--max-time','120','--connect-timeout','12',
             '--max-filesize',str(limit),'--output',tmp.name,'--write-out','%{size_download} %{http_code}',url]
        p=subprocess.run(cmd,capture_output=True,text=True)
        row.update(received_bytes=os.path.getsize(tmp.name),curl_transfer=p.stdout)
        if p.returncode:
            row.update(status='failed',error=p.stderr[:350],curl_exit=p.returncode)
        else:
            raw_path=Path(tmp.name)
            try:
                with raw_path.open() as f: data=json.load(f)
                if not isinstance(data['steps'],list) or not data['steps']: raise ValueError('No steps')
                if data['agent']!=model: raise ValueError('Unexpected model agent identity')
                steps=[{k:s.get(k) for k in ('num','action','axtree','url','open_pages_urls','last_action_error')} for s in data['steps']]
                if [s['num'] for s in steps]!=list(range(len(steps))) or any(not isinstance(s['axtree'],str) for s in steps): raise ValueError('Incomplete observation sequence')
                if not isinstance(data['goal'],str) or not data['goal'].strip(): raise ValueError('Invalid goal')
                save(output,dict(goal=data['goal'],seed=data.get('seed'),steps=steps))
                row.update(status='complete',step_count=len(steps),raw_sha256=sha(raw_path),visible_sha256=sha(output))
            except (ValueError,KeyError,TypeError) as exc:
                row.update(status='invalid',error=str(exc))
    save(audit_file,row)
    return row

def ingest(spec, from_rank, to_rank):
    for t,plan in spec['dev_candidates'].items():
        if plan['rank']<from_rank or plan['rank']>to_rank:continue
        remaining=BUDGET-sum(load(f)['received_bytes'] for f in (ROOT/'source_audit').glob('*.json'))
        if remaining<4*1024*1024:break
        support=[m for m in MODELS if m!=plan['query_model']]
        groups=list(zip(['S1','S2','S3','Q1'],support+[plan['query_model']]))
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda x:fetch(t,x[0],x[1],plan['paths'][x[1]],min(CAP,remaining//4)),groups))
        print(t,[(r['role'],r['status'],r.get('step_count',r.get('error'))) for r in results],flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--first',type=int,default=1)
    parser.add_argument('--last',type=int,default=10)
    args=parser.parse_args()
    ingest(freeze(),args.first,args.last)
