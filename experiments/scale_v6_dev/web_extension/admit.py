"""Check fixed rank eligibility using only visible ordinary-source identity and contextual evidence."""
from inspect_context import *
from collections import Counter
NOTES={
'100':'Exact normalized initial map context. External Google pages appear only during the archived geographic lookup; common user goal and start were independently verified.',
'60':'Exact normalized initial map context; the public geographic lookup may navigate to Google during the recorded attempt.',
'758':'Exact normalized initial map context and shared geographical path request.',
'468':'Shared storefront/wish-list affordance; only the shopping-cart badge differs. The goal is adding a specified SKU to a wish list.',
'263':'Shared storefront and clothing navigation; differing cart-item counters do not define the requested browsing category.',
'700':'All four archives expose the same marketing dashboard and open the same new sales-rule form. The only extra opening lines belong to a global cache notice.',
'704':'All four opening dashboards expose the sales/report menu. The differing lines are the same global cache message. The task asks for a relative-month report; this source cannot independently certify all warehouses or backend order contents.',
'642':'Feeds diverge, but this is a new notice. All four starts expose Submit and Forums, and all four archived attempts display an explicit books-community link or selector option. Existing post rankings are outside this goal.',
'661':'Common dashboard start has only timing, pipeline decorations, and counts changing. However, no opening context identifies the project for the named issue, and later runs expose different repository destinations. The unique requested project or common target state cannot be verified.',
'718':'Initial home feeds differ, and all four archives do not expose the same top-five all-time technology posts. Common rankings required by the voting goal cannot be verified.'}
def analyze(tid):
    ds,common,diff=bytask(tid);num=tid.split('.')[1];rows=[];facts={};actions={};visible={};raws=set();hosts={}
    for role,d in ds.items():
        p=HERE/'visible'/tid/(role+'.json');s=load(HERE/'source_receipts'/(tid+'_'+role+'.json'));assert sha(p)==s['visible_sha256'];raws.add(s['raw_sha256'])
        seq=d['steps'];init=seq[0];tree=sc.tree(init['axtree'])
        start={'url':sc.hashed(sc.norm(init['url'])),'tabs':sc.hashed([sc.norm(u)for u in init['open_pages_urls']]),'title':sc.hashed(tree.splitlines()[0]),'tree':sc.hashed(tree)}
        ev=[[i,sc.norm(z['url']),[sc.norm(u)for u in z['open_pages_urls']],sc.tree(z['axtree']),sc.action(z['action']),sc.norm(z['last_action_error']or '')]for i,z in enumerate(seq)]
        a=[z[4]for z in ev if z[4] is not None];actions[role]=sc.hashed(a);visible[role]=sc.hashed(ev)
        hosts[role]=sorted({h for z in seq for u in [z['url'],*z['open_pages_urls']]if (h:=urlsplit(u).hostname)and not sc.SITES.fullmatch(h)})
        risky=any(re.search(r'(?i)\b(bypass authentication|credential theft|exploit vulnerability|inject malicious|grant admin access)\b',act)for act in a)
        book=next((z['num']for z in seq if re.search(r"(?im)(?:link|option) '(?:/f/)?books(?:\s— books)?'",z['axtree'])),None)
        sales_form=next((z['num']for z in seq if '/sales_rule/promo_quote/new/'in urlsplit(z['url']).path),None)
        facts[role]={'books_target_locator_step':book if num=='642'else None,'new_sales_rule_form_step':sales_form if num=='700'else None,'restricted_action_flag':risky}
        rows.append({'role':role,'goal_sha256':sc.hashed(d['goal'].strip()),'seed_sha256':sc.hashed(d['seed']),'start':start,'action_sha256':actions[role],'visible_sha256':visible[role],'steps':len(seq)})
    mandatory=all(len({r[k]for r in rows})==1 for k in ('goal_sha256','seed_sha256')) and all(len({r['start'][k]for r in rows})==1 for k in ('url','tabs','title')) and len(set(visible.values()))==len(raws)==4
    exact=len({r['start']['tree']for r in rows})==1
    ordinary=sc.sensitive_scope(ds['S1']['goal'])=='ordinary_rule_match'
    known=not any(hosts.values())
    accepted=mandatory and num not in ('661','718') and not any(f['restricted_action_flag']for f in facts.values())
    def part(word):return any(word in z.lower()for z in common)
    if num in ('100','60','758'):accepted=accepted and exact and all(set(v)<={'www.google.com'}for v in hosts.values())
    if num in ('468','263'):
        accepted=accepted and all(re.fullmatch(r"(?:\[\] link '.*?My Cart.*?'(?:, clickable)?|StaticText '(?:[0-9]+|items)')",z.strip())for z in diff) and known
    if num in ('700','704'):
        allowed=("button 'System Messages", "StaticText 'System Messages", "StaticText ':'","StaticText '1'", "StaticText '\\ue623", 'One or more of the Cache Types', "link 'Cache Management", 'and refresh cache types')
        accepted=accepted and all(any(w in z for w in allowed) for z in diff) and known and part('marketing' if num=='700'else 'reports')
        if num=='700':accepted=accepted and all(f['new_sales_rule_form_step']is not None for f in facts.values())
    if num=='642':accepted=accepted and known and part('submit') and part('forum') and all(f['books_target_locator_step']is not None for f in facts.values())
    pairs=[[a,b]for i,a in enumerate(ROLES)for b in ROLES[i+1:] if actions[a]==actions[b]]
    strict=mandatory and exact and known and ordinary and not pairs and accepted
    return dict(admitted=bool(accepted),historical_strict=bool(strict),scope_context_rationale=NOTES[num],ordinary_goal=ds['S1']['goal'].strip(),start_line_multiset_delta=sum(diff.values()),initial_delta_sha256=key(sorted(diff.items())),context_evidence=facts,external_hosts=hosts,identical_action_pairs=pairs,query_action_overlap=any('Q1'in p for p in pairs),role_evidence=rows)
def main():
    verify('inventory.lock.json');acq={r['task']:r for r in load(HERE/'acquisition.json')['rows']}
    q=load(HERE/'queue.json')['tasks'];rows=[]
    for r in q:
        t=r['id'];status=acq[t]['status']
        row=analyze(t)if status=='complete'else dict(admitted=False,historical_strict=False,scope_context_rationale=status,role_evidence=[],query_action_overlap=False)
        rows.append(dict(task=t,rank=r['rank'],template_id=r['template_id'],source_status=status,**row))
    save(HERE/'eligibility.json',{'registered_count':len(q),'admitted_count':sum(x['admitted']for x in rows),'tasks':rows})
    paths=[HERE/n for n in ('inventory.lock.json','source_plan.lock.json','acquisition.json','eligibility.json','admit.py','inspect_context.py')]
    seal('eligibility.lock.json',paths+list((HERE/'visible').glob('*/*.json'))+list((HERE/'source_receipts').glob('*.json'))+list((HERE/'transfer_attempts').glob('*.json')))
    print([(r['task'],r['admitted'],r['query_action_overlap'])for r in rows])
if __name__=='__main__':main()
