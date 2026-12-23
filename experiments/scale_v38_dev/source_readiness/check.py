"""Replicate inventory using only frozen aggregates, role IDs and exporter structure."""
import argparse
import ast
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
E = HERE.parents[1]
REV = '152b7c78258fffffccea9b38ef9210e7bcd2dfcd'
REPO = 'wbsg-uni-mannheim/WebMall-Interfaces'
V36 = E/'scale_v36_dev/new_source'
V37 = E/'scale_v37_dev/webmall_intake'
MCP = 'results/mcp/'
def h(b):
    return hashlib.sha256(b).hexdigest()
def read(p):
    return json.loads(p.read_bytes())
def dump(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
def request(url):
    with urlopen(Request(url,headers={'User-Agent':'read-only-inventory'}),timeout=20) as r:
        return r.read()

def public_schema():
    c = read(V37/'state_contract.json')
    code = request(c['url'])
    assert h(code)==c['source_sha256']
    tree = ast.parse(code.decode())
    assignment, = [x for x in ast.walk(tree) if isinstance(x,ast.Assign)
                   and any(isinstance(t,ast.Name) and t.id=='history_entry' for t in x.targets) and isinstance(x.value,ast.Dict)]
    keys = [k.value for k in assignment.value.keys if isinstance(k,ast.Constant)]
    reset, = [x for x in ast.walk(tree) if isinstance(x,ast.AsyncFunctionDef) and x.name=='reset_all_hybrid_carts']
    direct_awaits = [x for x in ast.walk(reset) if isinstance(x,ast.Expr) and isinstance(x.value,ast.Await)]
    assert len(direct_awaits)==1 and 'ainvoke' in ast.unparse(direct_awaits[0])
    api='https://api.github.com/repos/'+REPO+'/git/'
    tree_raw=request(api+'trees/'+REV+'?recursive=1')
    listing=json.loads(tree_raw);assert not listing['truncated']
    blobs=[x for x in listing['tree'] if x['type']=='blob']
    commit=json.loads(request(api+'commits/'+REV));assert commit['sha']==REV
    source_entry,=[x for x in blobs if x['path']==c['source_path']]
    assert hashlib.sha1(b'blob '+str(len(code)).encode()+b'\0'+code).hexdigest()==source_entry['sha']
    return {'revision':REV,'tree_git_sha':commit['tree']['sha'],'tree_archive_projection_same_paths':set(read(V36/'tree.json')['paths']).issubset({x['path'] for x in blobs}),
            'git_verification':{k:commit['verification'][k] for k in ('verified','reason')},'total_tree_blobs':len(blobs),
            'publisher_dir_file_metadata':{x['path']:{'git_blob':x['sha'],'bytes':x['size']} for x in blobs if x['path'].startswith(MCP) and not x['path'].endswith('.DS_Store')},
            'explicit_sidecar_filename_hits':[x['path'] for x in blobs if x['path'].startswith(MCP) and any(s in x['path'].lower() for s in ('attest','snapshot','signature','checksum','cart_state','session_state','reset_receipt','termination'))],
            'pinned_writer':{'url':c['url'],'sha256':h(code),'git_blob':source_entry['sha'],'reset_site':direct_awaits[0].lineno,'history_dict_definition_line':assignment.lineno,'history_direct_keys':keys},
            'scope':'Repository Git metadata and the benchmark writer were fetched. No result CSV, episode or history body was fetched. Git verification applies at commit level.'}

def aggregate():
    root=read(V36/'registration.lock.json');checked=read(V37/'status.json');inventory=read(E/'scale_v36_dev/formal_reserve/inventory.json')
    all_counts=root['categories']
    used=Counter(t.rsplit('_Task',1)[0] for t in [root['registered_task']]+[r['task'] for r in checked['tasks']])
    left={k:v-used[k] for k,v in all_counts.items()}; assert sum(left.values())==checked['protected_task_ids']==84
    workflows={'Webmall_Add_To_Cart','Webmall_Checkout','Webmall_EndToEnd'}
    exact_names={'Webmall_Single_Product_Search','Webmall_Cheapest_Product_Search'}
    total_workflow=sum(left[k] for k in workflows)
    issuer=read(HERE/'publisher_metadata.json'); files=issuer['publisher_dir_file_metadata']
    selected_dirs={str(Path(s['path']).parent) for s in root['roles'].values()}
    current_dirs={d:[n for n in files if str(Path(n).parent)==d] for d in sorted(selected_dirs)}
    assert all(root['roles'][s]['git_blob']==files[root['roles'][s]['path']]['git_blob'] for s in root['roles'])
    assert not issuer['explicit_sidecar_filename_hits']
    optimistic={str(n):round(100*(-math.expm1(math.log(.05)/n)),2) for n in (19,20,64,84,149)}
    return {'input_hashes':{str(p.relative_to(E)):h(p.read_bytes()) for p in [V36/'registration.lock.json',V36/'tree.json',V37/'status.json',V37/'state_contract.json',E/'scale_v36_dev/formal_reserve/inventory.json',HERE/'publisher_metadata.json']},
            'heldout_identities':sum(left.values()),'remaining_by_published_category':left,'category_named_write_workflow_candidates':total_workflow,
            'category_named_search_or_recommendation_candidates':sum(left.values())-total_workflow,
            'exact_item_or_minimum_price_category_candidates':sum(left[k] for k in exact_names),
            'categories_not_among_seven_previously_read_cases':{k:v for k,v in left.items() if not used[k]},
            'named_probe_categories_not_verified_independent':len(left),'published_artifact_counts_in_four_frozen_model_dirs':{d:len(n) for d,n in current_dirs.items()},
            'scope_certification':{'equal_whole_requests_among_six':checked['raw_full_request_equal_for_all_roles'],'complete_source_snapshot_admitted_among_six':checked['strict_source_snapshot_admission'],
                                  'historical_backend_versions_all_proven':checked['all_historical_backend_versions_proven'],'reserve_bodies_read_here':0,'new_formal_cases':0},
            'other_metadata_only_task_counts':{k:inventory[k]['count'] for k in ('AgentChangeBench','ORO','STATE','ALFWorld')},
            'zero_added_false_violations_one_sided_95_upper_percent_if_all_independent_nonviolating':optimistic,
            'original_paired_net_false_penalty_margin_pp':2}
def main():
    p=argparse.ArgumentParser();p.add_argument('--refresh-official-metadata',action='store_true');p.add_argument('--write',action='store_true')
    o=p.parse_args()
    if o.refresh_official_metadata:dump(HERE/'publisher_metadata.json',public_schema())
    result=aggregate()
    if o.write: dump(HERE/'counts.json',result)
    else: assert result==read(HERE/'counts.json')
    print('OK:',result['heldout_identities'],'identities,',result['exact_item_or_minimum_price_category_candidates'],'exact item/price category candidates; zero newly reviewed episodes.')
if __name__=='__main__':main()
