"""Task-relevant state readback and fixed exclusion all-ten census without hidden labels."""
from facts import *
ZIP_CACHE=('System Messages','Cache Types','Cache Management','and refresh cache types.',"StaticText ':'","StaticText '1'","StaticText '\\ue623'")
def history_tree(d):
    for z in d['steps']:
        if urlsplit(z['url']).path!='/sales/order/history/':continue
        lines=present(z['axtree']).splitlines()
        tables=[]
        for i,s in enumerate(lines):
            if not re.match(r'^\s*(?:\[\] )?table(?:\s|$)',s):continue
            indent=len(s)-len(s.lstrip());j=i+1
            while j<len(lines) and len(lines[j])-len(lines[j].lstrip())>indent:j+=1
            sub=lines[i:j]
            dates=sum(bool(re.search(r'\b(?:\d{1,2}/\d{1,2}/\d{2,4}|\d{4}-\d{2}-\d{2})\b',s)) for s in sub)
            if dates>0:tables.append({'rows_with_dates':dates,'table_lines':len(sub),'table_sha256':sc.hashed(sub)})
        return {'step':z['num'],'date_bearing_tables':tables}
    return None

def context(tid,docs,delta,f):
    flags=f['same_across_four']
    if flags['initial_tree']:return 'exact_normalized_tree',True,{}
    if not delta:return 'same_normalized_line_multiset',True,{}
    if tid=='webarena.623':
        affordance=re.compile(r"^\s*\[\] (?:link|button) '(Submit|Forums)'",re.I)
        controls={r:sorted(affordance.match(line)[1].casefold() for line in present(x['steps'][0]['axtree']).splitlines() if affordance.match(line)) for r,x in docs.items()}
        found=all_support(docs,r"(?:link|option) '(?:/f/)?relationship_advice(?:'|\s—)")
        same=all(v==['forums','submit'] for v in controls.values()) and all(v is not None for v in found.values()) and not any(affordance.match(s) for s in delta)
        return 'common_forum_target_and_submission_controls_feed_varies',same,{'start_controls':controls,'first_target_forum_link_or_option_steps':found,'limitation':'ranked feed and its contents differ; no assurance of the complete forum backend'}
    if tid=='webarena.48':
        reports={r:history_tree(d) for r,d in docs.items()}; snap=[v['date_bearing_tables'] if v else [] for v in reports.values()]
        same=all(re.match(r"\s*(?:\[\] link 'My Wish List(?: 1 item)?'(?:, clickable)?|StaticText '1 item')$",s) for s in delta)
        same=same and all(len(x)==1 for x in snap) and all(x==snap[0] for x in snap)
        return 'same_first_observed_personal_order_table_only_wishlist_count_differs',same,{'first_order_history_table_by_role':reports,'limitation':'only common visible dated order table verified; storage not replayed'}
    if tid=='webarena.698':
        ac={r:next((z['num'] for z in d['steps'] if re.search(r'/catalog/product/new/set/\d+/type/simple(?:/|$)',urlsplit(z['url']).path)),None) for r,d in docs.items()}
        paths={sc.norm(urlsplit(d['steps'][ac[r]]['url']).path) for r,d in docs.items() if ac[r] is not None}
        same=all(any(w in s for w in ZIP_CACHE) for s in delta) and all(re.search(r'\bcatalog\b',d['steps'][0]['axtree'],re.I) for d in docs.values()) and all(v is not None for v in ac.values()) and len(paths)==1
        return 'shared_simple_product_form_cache_notice_differs',same,{'first_simple_product_form_step':ac,'same_form_path':len(paths)==1,'limitation':'initial catalog controls verified, complete database not independently snapshotted'}
    if tid=='webarena.517':
        same_item_page=len({sc.norm(d['steps'][0]['url']) for d in docs.values()})==1
        wish_delta=any('wish list' in s.casefold() for s in delta)
        before={r:any('/wishlist' in urlsplit(z['url']).path for z in d['steps'][:-1]) for r,d in docs.items()}
        assert same_item_page and wish_delta and not any(before.values())
        return 'wish_list_initial_membership_unresolved',False,{'same_product_page':same_item_page,'different_initial_wish_list_badges':wish_delta,'preterminal_wish_list_page_seen':before,'limitation':'whether this item was already on each account list was not observed before adding; all four action strings are identical'}
    return 'initial_target_state_unresolved',False,{}
def run():
    verify('source_projections.lock.json');verify('context_plan.lock.json')
    inputrows=load(HERE/'acquisition.json')['rows'];scope=load(HERE/'ordinary_scope.json')
    queue=load(HERE/'queue.json')['tasks'];indices=load(HERE/'reference_keys.json')['records']
    eligible=[];stage_paths={'support':{},'query':{}}
    for t,r in zip(queue,inputrows):
        tid=t['id'];assert tid==r['task']
        rec={'task':tid,'rank':t['rank'],'template_id':t['template_id'],'retrieval_status':r['status'],'ordinary_goal_approved':scope[tid]['allowed']}
        if r['status']!='complete':
            eligible.append(dict(**rec,admitted=False,eligibility_reason=r['status'],role_evidence=[]));continue
        docs,rt,delta,identity=base(tid)
        allflags=identity['same_across_four']
        required=all(allflags[x] for x in ('goal_sha256','seed_sha256','initial_url','initial_tabs','initial_title'))
        required=required and all(identity[k] for k in ('raw_distinct','visible_distinct','source_model_distinct'))
        required=required and all(not x['restricted_action_flag'] for x in rt) and scope[tid]['allowed']
        kind,quali,extra=context(tid,docs,delta,identity)
        ext=set().union(*(set(x['external_hosts']) for x in rt))
        hosts_ok=not ext or (t['sites']==['map'] and ext<={'www.google.com'})
        admitted=required and quali and hosts_ok
        label=kind if required and hosts_ok else ('external_destination_outside_registered_scope' if not hosts_ok else 'failed_common_role_or_scope_gate')
        strict=admitted and kind=='exact_normalized_tree' and not ext and not identity['identical_action_pairs']
        eligible.append(dict(**rec,admitted=admitted,historical_strict=strict,eligibility_reason=label,initial_state_tier=kind,independent_reference_key_only=True,
                         initial_and_run_identity=identity,role_evidence=rt,target_state_witness=extra,scope_approved_hosts=hosts_ok))
        if admitted:
            for name,roles in [('support',('S1','S2','S3')),('query',('Q1',))]:
                stage_paths[name][tid]=[{'role':role,'path':f'visible/{tid}/{role}.json','sha256':sha(HERE/'visible'/tid/(role+'.json'))} for role in roles]
    assert len(eligible)==10 and len(indices)==40
    n=sum(r['admitted'] for r in eligible)
    save(HERE/'eligibility.json',{'registered_count':10,'admitted_count':n,'structural_fully_downloaded_tasks':sum(r['status']=='complete' for r in inputrows),
                                  'source_roles_acquired':sum(r['roles_projected'] for r in inputrows),'admitted_sources':n*4,
                                  'admitted_supports':n*3,'admitted_queries':n,'tasks':eligible})
    eps=[]
    for role,lookup in stage_paths.items():
        path=HERE/(role+'_materials.json')
        save(path,{'role':role,'tasks':lookup,'records':sum(len(rs) for rs in lookup.values()),'expert_values_included':False})
        eps.append(path)
    lock('eligibility.lock.json',[HERE/'context_plan.lock.json',HERE/'source_projections.lock.json',HERE/'eligibility.json',HERE/'admit.py',*eps])
    print('registered',len(eligible),'eligible',n,[(r['task'],r['eligibility_reason'],r['admitted']) for r in eligible])
if __name__=='__main__':run()
