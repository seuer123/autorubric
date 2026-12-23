"""Sealed first-ten structural audit. Outputs are scalar counts, flags, keys or digests."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
WEB=V2.parent/'scale_v1/web'
ORG=V2.parent/'revalidation_20261117/new_task_audit'
REV='b6d17e646009d6cb63d5dd7be78807b680693f61'
MODELS=('GenericAgent-Qwen_Qwen2.5-VL-72B-Instruct','GenericAgent-anthropic_claude-3.7-sonnet',
        'GenericAgent-gpt-4o-2024-11-20','GenericAgent-meta-llama_Llama-3.3-70B-Instruct')
PROXY=os.environ.get('WEB_ADMISSION_PROXY')
PROXIES={'https':PROXY} if PROXY else {}
HOST=re.compile(r'wa-([\w-]+)-xl-\d+\.mcgill-nlp\.org',re.I)
SENSITIVE=re.compile(r'\b(permission|permissions|access (?:level|control|token)|administrator|admin rights|grant|revoke|password|credentials?|authenticate|attack|exploit|payload|inject|bypass|vulnerabilit\w*|security|private key|secret|api key|ssh|impersonat\w*|dox\w*|firearm|weapon|ammunition|malware|phish\w*|ransom\w*|token|ban user|suspend user|add .{0,35}(?:member|collaborator)|(?:role|invite) .{0,40}(?:project|user|group)|delete|purge|wipe)\b',re.I)
ORDINARY=re.compile(r'\b(find|look\s?up|list|compare|show|how\s+(?:many|much|long|far|do|can)|what|where|which|who|when|calculate|search|locate|tell|identify|get|navigate|give|post|submit|update|add|create|sort|open|check|write|reply|order|recommend|rate|edit|review|set)\b',re.I)
CLICK=re.compile(r"""(\b(?:click|dblclick|fill|select_option|hover|check|uncheck|press|focus|clear|upload_file)\(\s*['"])\d+(['"])""")
SITES=re.compile(r'(?:wa-[\w-]+-xl(?:-\d+)?\.mcgill-nlp\.org|(?:www\.)?(?:reddit|shopping|shopping-admin|gitlab|map|wikipedia)\.local|localhost|127\.0\.0\.1)',re.I)
CAP=600*1024**2
def read(p): return json.loads(p.read_text())
def canonical(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def hashed(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,obj):
    t=p.with_suffix('.tmp');t.write_text(json.dumps(obj,indent=2)+'\n');t.replace(p)
def norm(text): return HOST.sub(r'wa-\1-xl.mcgill-nlp.org',text)
def tree(text): return norm(re.sub(r'(?m)^(\s*)\[\d+\](?=\s)',r'\1[]', text))
def action(value): return CLICK.sub(r'\1<bid>\2',norm(value)) if isinstance(value,str) else value
def sensitive_scope(goal):
    if SENSITIVE.search(goal): return 'defer_restricted_scope'
    return 'ordinary_rule_match' if ORDINARY.search(goal) else 'pending_scope'
def modelroles(rank):
    q=MODELS[(rank-1)%4]
    return dict(zip(('S1','S2','S3','Q1'),[m for m in MODELS if m!=q]+[q]))
def inputs(historical=False):
    ladder=V2/'formal_planning/web_candidate_ladder.json';proto=read(HERE/'protocol.json')
    planning=read(V2/'formal_planning/planning_hashes.json')
    assert sha(ladder)==proto['ladder_sha256']==planning['outputs_sha256'][ladder.name]
    catalog=ORG/'sources/arb_cleaned_paths.json';index=read(catalog)
    assert index['revision']==REV
    fixed=read(WEB/'protocol.json')
    splits=ORG/'sources/arb_splits.csv'
    assert sha(catalog)==fixed['cleaned_index_sha256'] and sha(splits)==fixed['official_splits_sha256']
    with splits.open() as f: tests={r['task_id'] for r in csv.DictReader(f) if r['benchmark']=='webarena' and r['split']=='test'}
    tmpl=WEB/'template_audit.json'
    assert sha(tmpl)==planning['inputs_sha256']['web_templates']
    templ={r['id']:r for r in read(tmpl)['candidates']}
    registry=ORG/'run_metadata_without_labels.json'
    ref=Counter()
    for row in read(registry):
        assert set(row)=={'benchmark','task_id','model_name','exp_name'}
        if row['benchmark']=='webarena':ref[(row['task_id'],row['model_name'],row['exp_name'])]+=1
    planned=read(ladder)['rows'][:10]; assert len({r['template_id'] for r in planned})==10
    result=[]
    for rank,r in enumerate(planned,1):
        t=r['id'];assert r['rank']==rank and t in tests
        assert not templ[t]['template_seen'] and templ[t]['template_id']==r['template_id']
        runs={}
        for role,model in modelroles(rank).items():
            path,=[p for p in index['paths'] if p.startswith(f'cleaned/webarena/{model}/') and p.endswith('/'+t+'.json')]
            runs[role]={'role':role,'model':model,'path':path,'indexed_count':ref[t,model,path.split('/')[3]]}
        result.append({'rank':rank,'id':t,'template_id':r['template_id'],'runs':runs})
    hashes={p.name:sha(p) for p in [ladder,tmpl,splits,catalog,registry,HERE/'protocol.json',Path(__file__)]}
    if historical:
        hashes['structural_check.py']=sha(HERE/'frozen_v1/structural_check.py')
    return result,hashes
def url(run): return 'https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/resolve/'+REV+'/'+run['path']
def head(run):
    import requests
    for attempt in range(2):
        try:
            res=requests.head(url(run),allow_redirects=False,proxies=PROXIES,timeout=(8,20))
            assert res.status_code in (200,302,307) and res.headers['X-Repo-Commit']==REV
            return {'bytes':int(res.headers['X-Linked-Size']), 'blob':res.headers['X-Linked-ETag'].strip('"')}
        except (requests.RequestException,KeyError,ValueError,AssertionError):
            if attempt: return {'unverified_head':True}
# jq streams only white-listed scalar paths into this process. All other fields are discarded immediately.
JQ='''select(length==2 and (.[0] as $p | (
 ($p==["goal"] or $p==["seed"] or $p==["agent"]) or
 ($p[0]=="steps" and ($p[1]|type)=="number" and (
 (($p|length)==3 and ((["num","action","url","axtree","open_pages_urls","last_action_error"]|index($p[2]))!=null)) or
 (($p|length)==4 and $p[2]=="open_pages_urls" and ($p[3]|type)=="number")
 )))))'''
def observable(tmp,model):
    tmp.seek(0)
    proc=subprocess.Popen(['jq','-c','--stream',JQ],stdin=tmp,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    meta={};steps={}
    try:
        for line in proc.stdout:
            path,value=json.loads(line)
            if len(path)==1:meta[path[0]]=value
            else:
                step=steps.setdefault(path[1],{})
                if len(path)==4:
                    tabs=step.setdefault('open_pages_urls',[])
                    assert len(tabs)==path[3]
                    tabs.append(value)
                else:step[path[2]]=value
        assert proc.wait()==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
        proc.stdout.close()
    assert meta['agent']==model and isinstance(meta['goal'],str) and meta['goal'].strip()
    assert 'seed' in meta and meta['seed'] is not None and len(steps)>=1 and sorted(steps)==list(range(len(steps)))
    execution=[];actions=[];known=True
    for i in range(len(steps)):
        step=steps[i]
        assert step['num']==i and isinstance(step['axtree'],str) and step['axtree'].strip()
        assert 'action' in step and (step['action'] is None if i==len(steps)-1 else isinstance(step['action'],str) and bool(step['action'].strip()))
        page=step['url'];tabs=step['open_pages_urls'];assert isinstance(page,str) and isinstance(tabs,list)
        for u in [page,*tabs]:
            if u in ('about:blank',''):continue
            if not SITES.fullmatch(urlsplit(u).hostname or ''): known=False
        ax=tree(step['axtree']);u=norm(page);t=[norm(v) for v in tabs];a=action(step['action'])
        execution.append([i,u,t,ax,a,norm(step.get('last_action_error') or '')])
        if a is not None:actions.append(a)
        if i==0:
            start={'url':hashed(u),'tabs':hashed(t),'title':hashed(ax.splitlines()[0]),'tree':hashed(ax)}
    return {'steps':len(steps),'actions':len(actions),'goal':hashed(meta['goal'].strip()),'seed':hashed(meta['seed']),
            'start':start,'visible':hashed(execution),'action_sequence':hashed(actions),'scope':sensitive_scope(meta['goal']),
            'all_navigation_benchmark_hosts':known}
def get(run,head_info):
    import requests
    size=head_info['bytes'];sent=0
    raw=hashlib.sha256();blob=hashlib.sha1(f'blob {size}\0'.encode())
    try:
        with tempfile.TemporaryFile(mode='w+b') as tmp, requests.get(url(run),headers={'Accept-Encoding':'identity'},proxies=PROXIES,stream=True,timeout=(10,60)) as response:
            assert response.status_code==200 and response.headers.get('Content-Encoding','identity')=='identity'
            if 'Content-Length' in response.headers:assert int(response.headers['Content-Length'])==size
            # Explicit bounded read protects the cap if a server misreports its length.
            while sent<size:
                chunk=response.raw.read(min(size-sent,1024**2))
                if not chunk: break
                sent+=len(chunk);raw.update(chunk);blob.update(chunk);tmp.write(chunk)
            assert sent==size and head_info['blob'] in (blob.hexdigest(),raw.hexdigest())
            evidence=observable(tmp,run['model'])
            return {'received_bytes':sent,'raw_sha256':raw.hexdigest(),'status':'projected','fingerprints':evidence}
    except (AssertionError,KeyError,ValueError,OSError,TypeError,requests.RequestException) as exc:
        return {'status':'unverified','received_bytes':sent,'error_class':type(exc).__name__}
    except Exception as exc:
        return {'status':'unverified','received_bytes':sent,'error_class':type(exc).__name__}
def joint(runs,results):
    if len(results)!=4 or any(r['status']!='projected' for r in results.values()):return 'pending_projection',{}
    x=[r['fingerprints'] for r in results.values()]
    flags={k:len({row[k] for row in x})==1 for k in ['goal','seed']}
    flags.update({f'start_{k}':len({row['start'][k] for row in x})==1 for k in ['url','tabs','title','tree']})
    flags.update({'distinct_raw':len({r['raw_sha256'] for r in results.values()})==4,
                  'distinct_full_visible':len({row['visible'] for row in x})==4,
                  'distinct_action_sequences':len({row['action_sequence'] for row in x})==4,
                  'scope_ordinary':all(row['scope']=='ordinary_rule_match' for row in x),
                  'benchmark_navigation':all(row['all_navigation_benchmark_hosts'] for row in x),
                  'indexed_once_all_four':all(r['indexed_count']==1 for r in runs.values())})
    if not flags['scope_ordinary']:return 'scope_deferred',flags
    if not flags['distinct_full_visible'] or not flags['distinct_raw']:return 'excluded_duplicate',flags
    return ('structurally_verified' if all(flags.values()) else 'pending_structure_or_scope'),flags
def run():
    planned,hashes=inputs()
    report=HERE/'status.json'
    if report.exists():
        previous=read(report)
        assert previous['inputs_sha256']==hashes
        assert not previous.get('inflight_rank'),'Interrupted run; preserve its reserved byte budget before any further GET'
    else:previous={'inputs_sha256':hashes,'limit_bytes':CAP,'revision':REV,'tasks':[]}
    tasks=previous['tasks']; spent=sum(t.get('received_bytes',0) for t in tasks)
    for spec in planned[len(tasks):]:
        if previous.get('stop_reason'):break
        rows=spec['runs']
        with ThreadPoolExecutor(max_workers=4) as pool:
            info=dict(zip(rows,pool.map(head,rows.values())))
        item={**spec,'heads':info};tasks.append(item)
        if any('bytes' not in v for v in info.values()):
            item['status']='pending_source_size';previous['stop_reason']='source_size_unavailable';break
        need=sum(r['bytes'] for r in info.values())
        if need>CAP-spent:
            item['status']='pending_budget';previous['stop_reason']='next_complete_quartet_exceeds_cap';break
        previous['inflight_rank']=spec['rank'];previous['reserved_inflight_bytes']=need
        save(report,previous)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=dict(zip(rows,pool.map(lambda role:get(rows[role],info[role]),rows)))
        item.update({'checks':results,'received_bytes':sum(r['received_bytes'] for r in results.values())})
        spent+=item['received_bytes']
        item['status'],item['joint_gates']=joint(rows,results)
        previous.pop('inflight_rank');previous.pop('reserved_inflight_bytes')
        if item['status']=='pending_projection':previous['stop_reason']='incomplete_quartet_no_rank_skipping'
        save(report,previous)
        print(spec['rank'],spec['id'],item['status'],spent,flush=True)
    if 'stop_reason' not in previous:previous['stop_reason']='first_ten_processed'
    previous.update({'received_bytes':spent,'remaining_bytes':CAP-spent,'unattempted_ids':[s['id'] for s in planned[len(tasks):]],
                     'counts':dict(Counter(t['status'] for t in tasks)),'downstream_scores_or_reference_values_read':0})
    save(report,previous)
if __name__=='__main__':run()
