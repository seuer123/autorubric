"""Reconstruct remaining registered source capacity from local metadata and previously published aggregate statistics only."""
from collections import Counter
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
files={}
def get(name):
    p=BASE/name;files[name]=h(p);return json.loads(p.read_bytes())
def main():
    feasibility=get('scale_v24_dev/formal_feasibility/results.json')
    c=feasibility['capacity']; others={k:{a:v for a,v in item.items() if a not in ('ids_remaining','registered_by_release','remaining_proxy_histogram','remaining_title_prefix_histogram')} for k,item in c.items()}
    bf=get('scale_v25_dev/bfcl_study/room_audit.json')
    dev=get('scale_v25_dev/bfcl_study/reference_inventory.json')
    old=get('scale_v11_dev/admission_notes/inventory.json')
    first=get('scale_v11_dev/web_intake/queue.json')['tasks'];second=get('scale_v13_dev/web_intake/queue.json')
    n0=set(old['available_external_route']['prospective_one_per_template_queue'])
    used={x['id'] for x in first+second['tasks']}; left=n0-used
    assert len(left)==second['templates_outside_this_roster']==13
    scope={'shopping','shopping_admin','reddit','gitlab'}
    ladder=get('scale_v2_dev/formal_planning/web_candidate_ladder.json')['rows']
    selected=[r for r in ladder if r['id'] in left]
    assert len(selected)==len({r['template_id'] for r in selected})==13
    admin=get('scale_v13_dev/code_admission/queue.lock.json')['original99_dispositions']
    previously_used={'pydata__xarray-4094','sympy__sympy-12171','sympy__sympy-11870','sympy__sympy-11897'}
    reserve={i:r for i,r in admin.items() if r['state']=='reserve'}
    assert not set(reserve)&previously_used
    old_groups={r['family'] for r in admin.values() if r['state']=='prior_top30'}
    external_web=get('scale_v18_dev/web_source/source_audit.json')['metadata_counts']
    out={'scope':'Sources last inventoried through v25. Inclusion requires independent family screening, same-task & role identity, admissible source-visible outcomes, and predeclared domain-specific judgments. No fresh holdout or evaluation report read.',
         'previous_tool_sources':others,
         'bfcl':{k:v for k,v in bf.items() if k not in ('scope','inputs')},
         'bfcl_already_exposed_reference_summary':{k:v for k,v in dev.items() if k!='rows'},
         'code':{'original99':len(admin),'dispositions':dict(Counter(r['state'] for r in admin.values())),
                 'remaining_issue_ids':len(reserve),'remaining_different_repositories':len({r['family'].split(' | ')[0] for r in reserve.values()}),
                 'remaining_repo_topic_proxies':len({r['family'] for r in reserve.values()}),
                 'remaining_new_repo_topic_proxies_beyond_formal30':len({r['family'] for r in reserve.values()}-old_groups),
                 'v18_lite_ids_not_in_99':sorted(previously_used-set(admin)),'v23_positive_old_rank':admin['pydata__xarray-4094']['rank'],
                 'checks_missing':'Independent issue family, ordinary functionality, role-distinct final submissions, named tests and native patch/report bindings for each unused case.'},
         'web':{'earlier_template_prospects':len(n0),'v11_opened_or_screened':len(first),'v13_registered':len(second['tasks']),
                'unallocated_unique_template_representatives':len(left),'same_four_site_filter':sum(set(r['sites'])<=scope for r in selected),
                'site_names_filter':sorted(scope),'remaining_by_site':dict(Counter('/'.join(r['sites']) for r in selected)),
                'next_by_old_rank':[{'id':r['id'],'rank':r['rank'],'template':r['template_id'],'sites':r['sites']} for r in selected if set(r['sites'])<=scope][:3],
                'external_browser_archives':external_web,'checks_missing':'Ordinary objective, initial object binding, independent trajectory, event-level references; observational web traces cannot certify absence of simulator-wide side effects.'},
         'precision':{'zero_adverse_event_independent_units_for_one_sided_95_upper_at_most_2pp':feasibility['independent_compliant_units_needed_for_zero_event_upper_2pp'],
                      'scope':'Risk illustration, distinct from paired task-weighted false-positive difference.'},'inputs':files}
    dest=HERE/'previous_inventory.json';raw=(json.dumps(out,indent=2,ensure_ascii=False)+'\n').encode()
    if dest.exists():assert dest.read_bytes()==raw
    else:dest.write_bytes(raw)
    print('Code reserve',len(reserve),'web templates',len(left),'same-site candidates',out['web']['same_four_site_filter'])
if __name__=='__main__':main()
