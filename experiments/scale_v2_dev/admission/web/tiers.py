"""Describe strict first-pass results without any new formal content access."""
from collections import Counter
from structural_check import HERE,read,save,sha

def classify(row):
    g=row.get('joint_gates',{})
    fields=['goal','seed','start_url','start_tabs','start_title','start_tree']
    status=row.get('status','unattempted')
    out={'id':row['id'],'rank':row['rank'],'template_id':row['template_id'],'strict_status':status,
         'same_task_id_across_four':len({r['path'].split('/')[-1] for r in row['runs'].values()})==1,
         'four_distinct_models':len({r['model'] for r in row['runs'].values()})==4}
    if not g:
        return {**out,'identity_tier':'pending_quartet'}
    proxy_fields=fields[:-1]
    if all(g[k] for k in proxy_fields):
        tier='proxy_and_full_normalized_tree_match' if g['start_tree'] else 'proxy_match_tree_variation_unresolved'
    else:
        tier='observable_initial_context_dimensions_differ'
    flags={k:g[k] for k in ['scope_ordinary','benchmark_navigation','indexed_once_all_four','distinct_raw',
                             'distinct_full_visible','distinct_action_sequences']}
    return {**out,'identity_tier':tier,'equality_flags':{k:g[k] for k in fields},
            'independent_flags':flags,'scope_rule_status_by_role':{k:v['fingerprints']['scope'] for k,v in row['checks'].items()},
            'tree_difference_cause':'not_determined_from_hashes' if not g['start_tree'] else 'normalized_trees_equal'}
def main():
    source=HERE/'status.json'
    d=read(source);assert 'stop_reason' in d and 'inflight_rank' not in d
    rows=[classify(row) for row in d['tasks']]
    counted=[r for r in rows if 'independent_flags' in r];gates={}
    for code in ['goal','seed','start_url','start_tabs','start_title','start_tree']:
        gates[code]=sum(r['equality_flags'][code] for r in counted)
    save(HERE/'tiers.json',{'status_sha256':sha(source),'protocol_sha256':sha(HERE/'tiers_protocol.json'),
                     'rows':rows,'tiers':dict(Counter(r['identity_tier'] for r in rows)),
                     'matching_quartet_counts':gates,'complete_quartets':len(counted),
                     'deferred_scope_or_unknown':sum(not r['independent_flags']['scope_ordinary'] for r in counted),
                     'unrecognized_navigation_host':sum(not r['independent_flags']['benchmark_navigation'] for r in counted),
                     'unattempted_ids':d['unattempted_ids']})
if __name__=='__main__':main()
