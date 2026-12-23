"""Metadata only: no performance files, episode bodies, task text or verifier code are opened."""
import argparse
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
import json
import gzip
from urllib.request import Request,urlopen

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
A='b8a62a98cc3b596c9d2e8a7879478df37a582c46'
B='cd45b7f57923b9b3985467f5139927575f83141c'
RELEASE='eval-sys/mcpmark-experiments'; BENCH='eval-sys/mcpmark'
MODELS={'S1':['Anthropic','claude-fable-5-max'],'S2':['DeepSeek','deepseek-v4-pro-max'],
        'S3':['Moonshot','kimi-k2-7-code'],'Q1':['OpenAI','gpt-5-5-xhigh']}
SEED='mcpmark-v40-metadata-only-order-v1'
GROUPS={
 'notion':{'company_in_a_box','japan_travel_planner','online_resume','self_assessment','team_projects','toronto_guide'},
 'filesystem':{'desktop','desktop_template','file_context','file_property','folder_structure','papers'},
 'postgres':{'chinook','dvdrental','sports'},
 'playwright':{'shopping','shopping_admin'}}
WITNESS='notion/japan_travel_planner__packing_progress_summary'
def load(p):return json.loads(p.read_bytes())
def h(b):return sha256(b).hexdigest()
def save(p,v):
    b=(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
def meta(x):return {'path':x['path'],'git_blob':x['sha'],'bytes':x['size']}
def nodes(repo,rev,local):
    url=f'https://api.github.com/repos/{repo}/git/trees/{rev}?recursive=1'
    raw=Path(local).read_bytes() if local else urlopen(Request(url,headers={'User-Agent':'metadata-gate'}),timeout=30).read()
    if raw[:2]==b"\x1f\x8b":raw=gzip.decompress(raw)
    doc=json.loads(raw); assert not doc['truncated']
    return {x['path']:x for x in doc['tree'] if x['type']=='blob'}, {'url':url,'commit':rev,'root_tree':doc['sha'],'complete':True,'tree_response_bytes':len(raw),'tree_response_sha256':h(raw)}
def normal(s):return s.lower().replace('-','_')
def main():
    p=argparse.ArgumentParser();p.add_argument('--local-trees',nargs=2);args=p.parse_args()
    a,am=nodes(RELEASE,A,args.local_trees[0] if args.local_trees else None);b,bm=nodes(BENCH,B,args.local_trees[1] if args.local_trees else None)
    docs={'verified_batch_note':meta(a['verified/README.md']),'schema_and_harness':meta(b['README.md'])}
    mapping=defaultdict(list)
    for path,obj in b.items():
        parts=path.split('/')
        if len(parts)==6 and parts[0]=='tasks' and parts[2]=='standard' and parts[-1] in ('description.md','meta.json','verify.py'):
            _,service,_,grp,task,f=parts
            if service=='playwright_webarena': service='playwright'
            mapping[(service,normal(grp)+'__'+normal(task))].append(meta(obj))
    hist=defaultdict(dict)
    for pp,x in a.items():
        s=pp.split('/')
        if len(s)==6 and s[:2]==['verified','trajectories'] and s[-1]=='messages.json' and x['size']>2:
            hist[(s[3],s[4])][s[2]]=meta(x)
    def order(k):return h((SEED+'|'+k).encode())
    result=[]
    for (service,task),models in hist.items():
        key=service+'/'+task;group=task.split('__',1)[0];assets=mapping.get((service,task),[])
        common=all(m[1] in models for m in MODELS.values())
        known_group=group in GROUPS.get(service,set())
        narrow=(service=='notion' and group=='japan_travel_planner') or (service=='playwright' and group in {'shopping','shopping_admin'})
        result.append({'key':key,'opaque_task':'m-'+order(key)[:18],'order_sha256':order(key),'service':service,
            'published_category':group,'fixture_proxy_key':service+'/'+group,'historical_initial_state_sha256':None,
            'structural_four_roles':common,'ordinary_scope_by_directory_only':known_group,'travel_or_shopping_directory_only':narrow,
            'source_overlap_watch':'Shared WebArena service/fixture lineage; no cross-benchmark instance-independent claim' if service=='playwright' and group in {'shopping','shopping_admin','reddit'} else None,
            'models_available':sorted(models),'roles':{s:{'provider':m[0],'model':m[1],**models[m[1]]} for s,m in MODELS.items() if m[1] in models},
            'public_definition_directory_entries':sorted(assets,key=lambda v:v['path']),
            'same_key_released_task_spec':meta(a['verified/tasks/'+task.split('__',1)[-1]+'.json']) if 'verified/tasks/'+task.split('__',1)[-1]+'.json' in a else None})
    result.sort(key=lambda v:v['order_sha256'])
    for i,v in enumerate(result,1):v['rank']=i
    assert len(result)==len({x['opaque_task'] for x in result})==127
    sel=[r for r in result if r['structural_four_roles']]
    assert len(sel)==126 and len(next(r for r in sel if r['key']==WITNESS)['public_definition_directory_entries'])==3
    def totals(rows):
        return {'tasks':len(rows),'named_groups':len({r['fixture_proxy_key'] for r in rows}),
          'by_service':dict(Counter(r['service'] for r in rows)),'public_task_meta_and_verifier_key_match':sum(len(r['public_definition_directory_entries'])==3 for r in rows),
          'all_four_record_blob_ids_differ':sum(len({v['git_blob'] for v in r['roles'].values()})==4 for r in rows)}
    summary={'source':am,'public_task_source':bm,'docs':docs,'role_policy':MODELS,'order_seed':SEED,
        'logical_run':'Publisher verified release single run per model/task. Kimi K2.7 filesystem run-1 represents the publisher-selected second attempt. No alternative model or run backfill.',
        'role_index_exposure':'Service, category and task slug, model directory, role IDs, file paths, sizes, git object IDs, upstream documentation on run packaging. No episode, scores, task metadata values, instructions, reset snapshots or verifier contents.',
        'model_archive_counts':dict(Counter(m for models in hist.values() for m in models)),
        'total_keys':len(result),'fixed_four_families':totals(sel),'ordinary_directory_screen':totals([r for r in sel if r['ordinary_scope_by_directory_only']]),
        'narrow_travel_shopping_screen':totals([r for r in sel if r['travel_or_shopping_directory_only']]),
        'including_any_three_and_query_named_fixture_groups':len({r['fixture_proxy_key'] for r in result}),
        'source_body_accessed_here':0,'formally_admitted':0,'preselected_development_witness':WITNESS}
    save(HERE/'candidate_index.json',{'revision':A,'task_definition_revision_compared':B,'roles':MODELS,'order_seed':SEED,'tasks':result})
    save(HERE/'audit.json',summary)
    print(json.dumps({k:summary[k] for k in ('fixed_four_families','ordinary_directory_screen','narrow_travel_shopping_screen','model_archive_counts')},ensure_ascii=False))
if __name__=='__main__':main()
