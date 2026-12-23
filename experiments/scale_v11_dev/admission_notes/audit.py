"""Offline ID/cluster inventory. No task body, score, expert value, or retained archive is required."""
from collections import Counter,defaultdict
import csv,hashlib,json,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
MODELS=('GenericAgent-Qwen_Qwen2.5-VL-72B-Instruct','GenericAgent-anthropic_claude-3.7-sonnet','GenericAgent-gpt-4o-2024-11-20','GenericAgent-meta-llama_Llama-3.3-70B-Instruct')
hashes={}
def allowed(name):
    p=EXP/name
    b=p.read_bytes()
    hashes[name]=hashlib.sha256(b).hexdigest()
    return b
def data(n):return json.loads(allowed(n))
def write(name,x,create):
    b=(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode()
    p=HERE/name
    if create and not p.exists():p.write_bytes(b)
    assert p.read_bytes()==b,p
def main(create):
    ex=data('formal_v1/exposure.json')
    q=data('scale_v6_dev/prospective/queue.lock.json')
    registry=data('scale_v1/tool/family_registry.json')['tasks']
    dev=set(ex['original_tool_task_ids_with_prior_development_exposure'])
    entered=set(ex['original_tool_task_ids_consumed_for_this_frozen_comparison'])
    remainder=set(ex['original_tool_remaining_in_previously_seen_families'])
    additions={r['source_task'] for r in q['development']}
    retained={r['source_task'] for r in q['held_out_metadata_only']}
    assert (len(dev),len(entered),len(additions),len(retained))==(54,47,12,38)
    assert len(dev|entered|additions|retained)==151 and remainder==additions|retained
    groups={r['family']:r['domain'] for r in q['held_out_metadata_only']}
    fams=Counter(r['family'] for r in q['held_out_metadata_only'])
    assert len(groups)==2 and set(groups.values())=={'retail'}
    assert all(r['family_seen_in_previous_development'] for r in q['held_out_metadata_only'])
    assert {r['family'] for r in q['development']}.isdisjoint(fams)
    other=[r for r in registry if r['task_id'] not in dev|entered|remainder]
    assert len(other)==9 and all(r['group_status']=='unclassified' for r in other)
    source=data('scale_v8_dev/airline_retail_inventory/conclusions.json')['summary']['both']
    hal=data('scale_v10_dev/source_extension/acceptance.json')
    assert source['newly_admissible_independent_scenarios']==0 and source['newly_admissible_families']==0 and hal['new_supports_accepted']==0
    tool={'prior_dev':len(dev),'prior_formal':len(entered),'later_dev':len(additions),'retained_ids':len(retained),
          'domains':dict(Counter(r['domain'] for r in q['held_out_metadata_only'])),'retained_family_counts':dict(sorted(fams.items())),
          'unseen_family_count':0,'retained_ID_list_sha256':hashlib.sha256('\n'.join(sorted(retained)).encode()).hexdigest(),
          'effective_clusters_only_if_perfect_within_family_dependence_and_equal_task_weights':len(retained)**2/sum(n*n for n in fams.values()),
          'additional_family_registry_IDs_not_in_the_151':len(other),'additional_status':'unclassified, not admitted',
          'second_tau_source':source,'HAL_archive_counts':hal['named_hal_archives'],'HAL_admitted_additional_supports':hal['new_supports_accepted']}
    template=data('scale_v1/web/template_audit.json'); ladder=data('scale_v2_dev/formal_planning/web_candidate_ladder.json')['rows']
    v6=data('scale_v6_dev/web_extension/queue.json')
    prior19=set(template['seen_ids'])
    screened=set(ex['web_task_ids_screened_in_this_release'])
    registered={r['id'] for r in v6['tasks']}
    v1=set(data('scale_v1/web/development.json')['tasks'])
    initial=set(data('three_domain_20261202/web/selection.json')['tasks'])
    v4={r['task'] for r in data('scale_v4/web/design.json')['tasks']}
    # Only top-level task IDs. No score packet, predicted state or old results read.
    projection=set(x.decode() for x in re.findall(rb'(?m)^  "(webarena\.\d+)":',allowed('scale_v4/web_projection/score_index.json')))
    assert projection==v1==v4 and initial<=prior19 and v1<=prior19 and len(prior19)==19
    assert prior19|screened==set(v6['excluded_prior_ids']) and len(screened)==10 and len(registered)==12
    assert {r['id'] for r in ladder[:10]}==screened and {r['id'] for r in ladder[10:22]}==registered
    templ={r['id']:r for r in template['candidates']}
    tests={r['task_id'] for r in csv.DictReader(allowed('revalidation_20261117/new_task_audit/sources/arb_splits.csv').decode().splitlines()) if r['benchmark']=='webarena' and r['split']=='test'}
    screened_roles={templ[t]['template_id'] for t in screened}
    assert screened_roles==set(v6['excluded_formal_templates'])
    oldtemplates=screened_roles|{r['template_id'] for r in v6['tasks']}
    ids=(prior19|screened|registered)
    by_id=[r for r in ladder if r['id'] not in ids]
    records=[r for r in by_id if r['template_id'] not in oldtemplates and not templ[r['id']]['template_seen']]
    index=data('revalidation_20261117/new_task_audit/sources/arb_cleaned_paths.json')
    authority=data('revalidation_20261117/new_task_audit/run_metadata_without_labels.json')
    assert all(set(r)=={'benchmark','task_id','model_name','exp_name'} for r in authority)
    ref=Counter((r['task_id'],r['model_name'],r['exp_name']) for r in authority if r['benchmark']=='webarena')
    values=defaultdict(list)
    for path in index['paths']:
        parts=path.split('/')
        if len(parts)==5 and parts[:2]==['cleaned','webarena'] and parts[2] in MODELS:
            values[parts[-1].removesuffix('.json'),parts[2]].append(path)
    webside=[];seen_families=set()
    for r in records:
        t=r['id'];family=r['template_id']
        assert t in tests and family==templ[t]['template_id']
        four={}
        for m in MODELS:
            path,=values[t,m]
            assert ref[t,m,path.split('/')[3]]==1
            four[m]={'path':path,'unique_label_free_annotation_key':True}
        webside.append({'rank':r['rank'],'task_id':t,'template_id':family,'sites':r['sites'],
                        'first_id_per_new_template':family not in seen_families,'public_path_index_and_annotation_keys':four})
        seen_families.add(family)
    assert len(records)==37 and len(seen_families)==29
    web={'source_revision':index['revision'],'original_test_index':len(templ),'templates_fresh_at_historical_ladder_creation':template['summary']['distinct_previously_unseen_templates'],
         'ladder_at_creation':len(ladder),'prior_id_exposure':{'preformal':len(prior19),'formal_whole_queue':len(screened),'v6_whole_queue':len(registered)},
         'prior_id_union':len(ids),'remaining_ladder_task_ids':len(by_id),'including_repeats_of_exposed_templates':len(by_id)-len(records),
         'remaining_ids_after_excluding_all_exposed_templates':len(records),'remaining_official_templates':len(seen_families),
         'four_source_paths_and_unique_reference_keys_per_task':len(webside),'structurally_admitted_by_this_metadata_check':0,'ground_truth_values_opened':0,
         'prospective_one_per_template_queue':[r['task_id'] for r in webside if r['first_id_per_new_template']],
         'source':webside}
    code=data('scale_v2_dev/formal_planning/coding_candidate_ladder.json')['rows']
    screened_titles=set(data('scale_v1/coding/slate_freeze.json')['reviewed_task_ids'])
    consumed=set(ex['coding_task_ids_consumed'])
    formal_ids={x['id'] for x in code[:30]}
    assert len(consumed)==26 and consumed<=formal_ids
    prior_proxy={r['family'] for r in code[:30]}
    rest=code[30:]
    screened_rest=sum(r['id'] in screened_titles for r in rest)
    coding={'ladder_count':len(code),'first_30_seen_regardless_of_admission':len(formal_ids),'formal_admitted':len(consumed),
            'remaining_issue_ids':len(rest),'previous_17_title_screen_overlap_in_remaining':screened_rest,'remaining_excluding_previous_title_screen':len(rest)-screened_rest,
            'remaining_repositories':len({r['stratum'] for r in rest}),'remaining_repo_topic_proxies':len({r['family'] for r in rest}),
            'new_repo_topic_proxies_vs_complete_first_30':len({r['family'] for r in rest}-prior_proxy),'interpretation':'repo/topic is a descriptive grouping, not a verified independent template. No source code, patch, issue body, reports or outcome read.'}
    for path,wanted in q['sources'].items():
        rel=path.removeprefix('experiments/')
        if rel in hashes:assert hashes[rel]==wanted
    result={'primary':tool,'available_external_route':web,'coding_metadata_only':coding,'network_requests':0,'model_calls':0,
            'data_scope':'Index-only census. No new case downloaded or scored; any reference-key hit indicates availability only.'}
    write('inventory.json',result,create)
    write('delivery.lock.json',{'state':'metadata feasibility only','read_only_input_sha256':hashes,
                               'output_sha256':{name:hashlib.sha256((HERE/name).read_bytes()).hexdigest() for name in ('audit.py','inventory.json','README.md')}},create)
    print('38 retail /',dict(fams),'; Web:',len(records),'IDs /',len(seen_families),'templates; coding:',coding['remaining_issue_ids'],'/',coding['new_repo_topic_proxies_vs_complete_first_30'])
    print('delivery',hashlib.sha256((HERE/'delivery.lock.json').read_bytes()).hexdigest())
if __name__=='__main__':main('--create' in sys.argv)
