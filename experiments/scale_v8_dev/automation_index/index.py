"""Inventory the pinned AutomationBench release. Raw simulation/evaluation files cannot be fetched."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import re
import urllib.error
import urllib.request

HERE=Path(__file__).resolve().parent
PIN='516730acfcf416465d6b53328e04fa164570e887'
HOST='https://huggingface.co'
TREE=HOST+'/api/datasets/illuin/daedalus-traces/tree/'+PIN+'/'
FILES=HOST+'/datasets/illuin/daedalus-traces/resolve/'+PIN+'/'
def sha(data):return hashlib.sha256(data).hexdigest()
def save(name,obj):
    b=(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode();p=HERE/name
    if p.exists():assert p.read_bytes()==b,name
    else:p.write_bytes(b)
allowed_fields={'agent.model','agent.temperature','agent.reasoning_effort','automationbench.split','automationbench.split_file','automationbench.seed',
  'automationbench.domains','automationbench.toolset','run.num_runs','memory.enabled','memory.retrieval_mode','benchmark','kind','category','setup'}
logs={};cached={}
def request(url):
    assert url.startswith(TREE) or (url.startswith(FILES) and url.endswith('/config.yaml'))
    if url in cached:return cached[url]
    with urllib.request.urlopen(url,timeout=25) as r:
        b=r.read(1_500_001)
        assert len(b)<=1500000 and not r.headers.get('Link','').strip(), 'unexpected pagination/overrun '+url
    cached[url]=b;logs[url]={'bytes':len(b),'sha256':sha(b),'type':'tree' if url.startswith(TREE) else 'run_config'}
    return b
def tree(path):return json.loads(request(TREE+path+'?limit=1000'))
def dirs(rows):return [r['path'] for r in rows if r['type']=='directory']
def scan_config(path,oid):
    b=request(FILES+path);assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==oid
    proj={};stack=[];lastpath=None
    for line in b.splitlines():
        hit=re.match(rb'^( *)([a-zA-Z_][\w-]*):(.*)$',line)
        if not hit:
            if lastpath=='automationbench.domains' and re.fullmatch(rb' *- +[\w.-]+',line):
                proj.setdefault(lastpath,[]).append(line.split(b'-',1)[1].strip().decode())
            continue
        ind,key,val=hit.groups();n=len(ind)
        while stack and stack[-1][0]>=n:stack.pop()
        stack.append((n,key.decode()));lastpath='.'.join(v for _,v in stack)
        if lastpath in allowed_fields and val.strip():
            safe=val.strip()
            if not re.fullmatch(rb"[a-zA-Z0-9._/+:'\x22\[\] ,=-]+",safe):raise ValueError('allowlisted scalar outside restricted grammar')
            proj[lastpath]=safe.decode().strip("'\x22")
    return {'file':path,'git_blob_oid':oid,'sha256':sha(b),'bytes':len(b),'fields':proj}
def scan(root):
    listing=tree(root);cf=next(x for x in listing if x['path']==root+'/config.yaml')
    cfg=scan_config(cf['path'],cf['oid']);rundirs=sorted(p for p in dirs(listing) if re.search(r'/run_[0-9]+$',p))
    def run(rp):
        rows=[];seen=set()
        for x in tree(rp):
            m=re.fullmatch(re.escape(rp)+r'/(operations\.[A-Za-z0-9_.-]+)\.json',x['path'])
            if not m or x['type']!='file':continue
            t=m[1];assert t not in seen;seen.add(t);assert x['size']>0 and x['oid']
            rows.append({'task_id':t,'git_blob_oid':x['oid'],'bytes':x['size'],'lfs_sha256':x.get('lfs',{}).get('oid'),
                         'archive':root,'run':rp.rsplit('/',1)[1]})
        return rows
    return cfg,[x for rp in rundirs for x in run(rp)]
def quantify(cfg,rows):
    scens=defaultdict(list)
    for r in rows:scens[r['task_id']].append(r)
    tasks=[];conditions={k:v['fields'] for k,v in cfg.items()}
    for t,xs in sorted(scens.items()):
        cells={(r['archive'],r['run']) for r in xs};assert len(cells)==len(xs)
        byarm=Counter(r['archive'] for r in xs); counts=Counter(conditions[r['archive']]['agent.model'] for r in xs)
        seeds={conditions[r['archive']].get('automationbench.seed') for r in xs}-{None,'null'}
        distinctobjects=len({r['lfs_sha256'] or r['git_blob_oid'] for r in xs})
        reps={r['run'] for r in xs}
        coverage={m:{r['run'] for r in xs if conditions[r['archive']]['agent.model']==m} for m in counts}
        qualified= len([m for m,rr in coverage.items() if len(rr)>=3])>=2
        tasks.append({'task_id':t,'task_file_slots':len(xs),'unique_content_identifiers_in_tree':distinctobjects,
                 'conditions':len(byarm),'distinct_run_labels_across_conditions':len(reps),'max_run_labels_within_one_condition':max(byarm.values()),
                 'distinct_declared_environment_seed_values':len(seeds),'archive_config_model_counts':dict(counts),
                 'strict_two_source_model_4S2Q':qualified})
    return {'task_identifiers':len(tasks),'object_slots':len(rows),'solver_models':sorted({v['agent.model'] for v in conditions.values()}),
       'config_automationbench_seeds':sorted({v.get('automationbench.seed','missing') for v in conditions.values()}),
       'task_ids_at_least_6_condition_run_slots':sum(r['task_file_slots']>=6 for r in tasks),
       'task_ids_at_least_6_different_tree_content_ids':sum(r['unique_content_identifiers_in_tree']>=6 for r in tasks),
       'task_ids_at_least_6_memory_conditions':sum(r['conditions']>=6 for r in tasks),
       'task_ids_at_least_6_distinct_run_labels':sum(r['distinct_run_labels_across_conditions']>=6 for r in tasks),
       'task_ids_at_least_6_trials_in_one_condition':sum(r['max_run_labels_within_one_condition']>=6 for r in tasks),
       'task_ids_with_6_distinct_documented_environment_seed_values':sum(r['distinct_declared_environment_seed_values']>=6 for r in tasks),
       'task_ids_with_at_least_2_solver_models':sum(len(r['archive_config_model_counts'])>=2 for r in tasks),
       'strict_two_model_4S2Q_tasks':sum(r['strict_two_source_model_4S2Q'] for r in tasks),'tasks':tasks}
def main():
    sec=dirs(tree('inference/automationbench')); assert sorted(s.split('/')[-1] for s in sec)==['judge-validation','main-results']
    primary=dirs(tree('inference/automationbench/main-results')); basenames=dirs(tree('baselines')); baseroot=[];exclude={}
    for p in basenames:
        ds=dirs(tree(p))
        if p+'/inference' in ds and p+'/inference/automationbench' in dirs(tree(p+'/inference')):
            baseroot.append(p+'/inference/automationbench')
        else:exclude[p]='no AutomationBench inference folder at that baseline'
    roots=sorted(primary+baseroot);cand={}
    for rp in dirs(tree('inference/automationbench/judge-validation')):
        listing=tree(rp); c=next((x for x in listing if x['path']==rp+'/config.yaml'),None)
        cand[rp]={'kind':'judge validation only; no run_N solver archive under folder','run_folders':sum(bool(re.search(r'/run_[0-9]+$',p)) for p in dirs(listing)),
                  'config':scan_config(c['path'],c['oid']) if c is not None else None}
    with ThreadPoolExecutor(6) as exe:blocks=list(exe.map(scan,roots))
    cfg={root:pair[0] for root,pair in zip(roots,blocks)};rows=[r for _,rs in blocks for r in rs]
    assert all(p['fields']['benchmark']=='automationbench' and p['fields']['automationbench.split']=='test' for p in cfg.values())
    out=quantify(cfg,rows)
    save('configs.json',{'revision':PIN,'root':TREE,'conditions':cfg,'excluded':exclude,'judge_validation':cand})
    save('tree_slots.json',{'paths':'<archive>/<run>/<task_id>.json','rows':rows})
    save('totals.json',{**out,'archived_file_bytes_not_transferred':sum(r['bytes'] for r in rows),'raw_trace_bytes_downloaded':0,'model_calls':0,
        'protocol_sha256':sha((HERE/'protocol.json').read_bytes()),'conditions':len(roots),'source_counts_by_condition':{root:len(rs) for root,(_,rs) in zip(roots,blocks)},
        'known_source_roles':'agent.model is the solver; none of generation.explorer_model, judge, memory retriever or auxiliary judge-validation has been counted as a second solver. Seed is config level, not an inferred per-run RNG value.'})
    save('receipts.json',{'url_receipts':logs,'successful_bytes':sum(r['bytes'] for r in logs.values()),'config_byte_total':sum(r['bytes'] for r in logs.values() if r['type']=='run_config'),
             'prior_tree_and_revision_discovery_bytes':1515+259+635+553+1306+13025+1497+152+114+246+266+1288+1369+832,
             'prior_key_only_config_discovery_bytes':3487+3535+3633,'note':'Additional dataset-landing-page web preview transport unknown; the preview itself was not fetched by this script or used.'})
    print({k:v for k,v in out.items() if k!='tasks'});print({k:v['fields'] for k,v in cfg.items()})
if __name__=='__main__':main()
