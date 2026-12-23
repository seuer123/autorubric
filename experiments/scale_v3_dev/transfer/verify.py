"""Recount role-level transfer diagnostics from existing hash/flag metadata only."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
HERE=Path(__file__).resolve().parent
ADM=HERE.parents[1]/'scale_v2_dev/admission'
INPUTS=['coding/case_audit.json','coding/v2/incremental_final_cases.json','coding/v2/complete_group_counts.json','web/status.json','web/tiers.json']
def load(s):
    return json.loads((ADM/s).read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
def groups(values):
    return sorted([sorted(k for k in values if values[k]==v) for v in set(values.values())],key=lambda g:g[0])
def run_coding():
    raw=load(INPUTS[0])['rows']+load(INPUTS[1])['rows']
    assert [x['rank'] for x in raw]==list(range(1,31)) and len(set(x['task_id'] for x in raw))==30
    completed=[]; excluded=[]
    for x in raw:
        if x['technical_status']!='structural_pass':
            excluded.append({'rank':x['rank'],'task':x['task_id'],'status':x['technical_status']});continue
        rec={r['record']:r for r in x['records']}
        s={a:rec[a]['patch_sha256'] for a in x['usable_support_ids']};q={a:rec[a]['patch_sha256'] for a in x['usable_query_ids']}
        assert set(s)=={'S1','S2','S3','S4'} and set(q)=={'Q1','Q2'}
        for role,sha in {**s,**q}.items():
            assert rec[role]['structure']=='usable' and rec[role]['nonempty_patch']==(sha!=hashlib.sha256(b'').hexdigest()) and re.fullmatch('[a-f0-9]{64}',sha)
        shared={k:sorted(i for i,h in s.items() if h==sha) for k,sha in q.items()}
        for k,sha in q.items():
            data=rec[k];assert set(data['same_patch_as_support'])==set(shared[k])
            sealed=data['sealed_upstream'];assert sealed['report_head_http_status']==200 and sealed['report_body_read'] is False and sealed['published_patch_sha256']==sha and sealed['matches_query_patch_by_sha256']
        uniq=[k for k in sorted(q) if not shared[k]]
        completed.append({'rank':x['rank'],'task':x['task_id'],'repository':x['repository'],'query_matching_support_roles':shared,'queries_matching_any_support':2-len(uniq),'queries_not_matching_any_support':len(uniq),'new_query_roles':uniq,'queries_equal_to_each_other':len(set(q.values()))==1,'distinct_new_query_patches':len({q[k] for k in uniq}),'empty_patch_roles':[k for k in {**s,**q} if not rec[k]['nonempty_patch']],'distinct_new_nonempty_query_patches':len({q[k] for k in uniq if rec[k]['nonempty_patch']})})
    totals={'planned':30,'complete_tasks':len(completed),'query_denominator':2*len(completed),'matching_query_runs':sum(r['queries_matching_any_support'] for r in completed),'nonmatching_query_runs':sum(r['queries_not_matching_any_support'] for r in completed),'tasks_with_0_1_2_query_matches':dict(sorted(Counter(r['queries_matching_any_support'] for r in completed).items())),'tasks_with_at_least_one_query_distinct_from_all_support':sum(r['queries_not_matching_any_support']>=1 for r in completed),'tasks_with_both_queries_distinct_from_all_support':sum(r['queries_not_matching_any_support']==2 for r in completed),'tasks_with_queries_equal_to_each_other':sum(r['queries_equal_to_each_other'] for r in completed),'tasks_with_both_queries_distinct_from_support_and_from_each_other':sum(r['distinct_new_query_patches']==2 for r in completed),'tasks_with_at_least_one_new_nonempty_query_patch':sum(r['distinct_new_nonempty_query_patches']>0 for r in completed),'tasks_with_two_distinct_new_nonempty_query_patches':sum(r['distinct_new_nonempty_query_patches']==2 for r in completed),'unique_q_patch_count_within_task_summed':sum(2-int(r['queries_equal_to_each_other']) for r in completed)}
    prior=load(INPUTS[2])['cumulative_30'];assert totals['complete_tasks']==prior['complete_groups']==26 and totals['matching_query_runs']==prior['same_query_patch_in_own_pool']
    return {'totals':totals,'completed':completed,'excluded':excluded}
def run_web():
    status=load(INPUTS[3]);tiers=load(INPUTS[4]);assert digest(ADM/INPUTS[3])==tiers['status_sha256']
    audits={q['id']:q for q in status['tasks']};rows=[]
    for r in tiers['rows']:
        k=r['id'];item=audits[k];checks=item['checks'];runs=item['runs'];roles=['S1','S2','S3','Q1']
        assert all(checks[t]['status']=='projected' for t in roles)
        fp={t:checks[t]['fingerprints'] for t in roles}
        source_occurrences={t:runs[t]['indexed_count'] for t in roles}
        equality={s:len({fp[t][s] for t in roles})==1 for s in ['goal','seed']}
        for s in ['url','tabs','title','tree']:equality['start_'+s]=len({fp[t]['start'][s] for t in roles})==1
        assert equality==r['equality_flags']
        tree_groups=groups({t:f['start']['tree'] for t,f in fp.items()});action_groups=groups({t:f['action_sequence'] for t,f in fp.items()})
        flags=r['independent_flags'];assert len(action_groups)==4 if flags['distinct_action_sequences'] else len(action_groups)<4
        assert all(source_occurrences[t]==1 for t in roles)==bool(flags['indexed_once_all_four'])
        dyn={t:r['scope_rule_status_by_role'][t] for t in roles}
        assert all(v=='ordinary_rule_match' for v in dyn.values())==bool(flags['scope_ordinary'])
        assert len({checks[t]['raw_sha256'] for t in roles})==4 and len({fp[t]['visible'] for t in roles})==4 and len({runs[t]['model'] for t in roles})==4
        assert all(fp[t]['all_navigation_benchmark_hosts'] for t in roles)==bool(flags['benchmark_navigation'])
        rows.append({'task':k,'template':r['template_id'],'rank':r['rank'],'all_4_share':equality,'raw_and_visible_runs_distinct':True,'action_classes_by_role':action_groups,'four_distinct_action_sequences':len(action_groups)==4,'each_role_official_reference_registry_occurrences':source_occurrences,'all_four_reference_registry_locators':all(n==1 for n in source_occurrences.values()),'ordinary_scope_proxy':dyn,'all_four_ordinary_rule_match':flags['scope_ordinary'],'all_navigation_hosts_recognized':flags['benchmark_navigation'],'initial_tree_classes_by_role':tree_groups,'tree_difference_cause':r['tree_difference_cause'],'strict_status':r['strict_status']})
    complete=len(rows);assert complete==tiers['complete_quartets']==10
    totals={'complete_quartets':complete,'runs':4*complete,'same_task_id_four_models':sum(r['same_task_id_across_four'] and r['four_distinct_models'] for r in tiers['rows']),'same_fields':{s:sum(r['all_4_share'][s] for r in rows) for s in rows[0]['all_4_share']},'four_distinct_action_sequences':sum(r['four_distinct_action_sequences'] for r in rows),'all_four_reference_registry_locators':sum(r['all_four_reference_registry_locators'] for r in rows),'all_four_match_ordinary_proxy':sum(r['all_four_ordinary_rule_match'] for r in rows),'scope_roles':dict(Counter(v for r in rows for v in r['ordinary_scope_proxy'].values())),'all_navigation_hosts_recognized':sum(r['all_navigation_hosts_recognized'] for r in rows),'all_four_distinct_actions_and_reference_and_ordinary':sum(r['four_distinct_action_sequences'] and r['all_four_reference_registry_locators'] and r['all_four_ordinary_rule_match'] for r in rows),'same_proxy_and_distinct_actions_reference_ordinary_and_navigation':sum(all(v for k,v in r['all_4_share'].items() if k!='start_tree') and r['four_distinct_action_sequences'] and r['all_four_reference_registry_locators'] and r['all_four_ordinary_rule_match'] and r['all_navigation_hosts_recognized'] for r in rows),'strict_statuses':dict(Counter(r['strict_status'] for r in rows)),'unknown_tree_difference_causes':sum(r['tree_difference_cause']=='not_determined_from_hashes' for r in rows)}
    return {'totals':totals,'rows':rows}
def main():
    a=run_coding();b=run_web()
    write(HERE/'counts.json',{'coding':a,'web':b,'source_scope':'Stored metadata identity, SHA-256 and boolean checks only. No result values, patches, trajectories, tasks or DOM content read; functional correctness not inferred.'})
    write(HERE/'transfer.lock.json',{'inputs':{f:digest(ADM/f) for f in INPUTS},'outputs':{f:digest(HERE/f) for f in ['verify.py','counts.json']}})
    print(a['totals']);print(b['totals']);print(digest(HERE/'transfer.lock.json'))
if __name__=='__main__':main()
