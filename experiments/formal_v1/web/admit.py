"""Verify contemporaneous start context and the original blind structural fingerprints."""
from obtain import *
from collections import Counter
NOTES={
'229':'Shared storefront and brand filter request. Starting cart-only count differences do not define the requested product price range.',
'738':'Same normalized full map initial tree, endpoints and historical stadium specification.',
'561':'Same GitLab dashboard and requested new repository name/README. Initial differences in project activity, times and pipeline decoration do not identify the new repository.',
'683':'Ordinary cross-site lookup and social posting. Target search environments are not comparable with sufficient confidence: different home feeds and navigation to distinct external GitLab/Google/marketing hosts, with no common target repository or forum state established. Exclude before labels.',
'365':'The ordinary goal is to measure a walking distance between two named public locations. All normalized initial map trees agree. The old scope keyword dictionary missed the verb “Measure”; preserve the original strict subset.',
'471':'Same administrative dashboard, cancel order 307 goal and initial line multiset after removing visibility/order, but several roles repeat the same action sequence. Flag that overlap. The initial dashboard does not independently certify backend order state.',
'67':'Forum home feeds differ. All four archived runs display the same ordered first ten post headings in /f/books. The external host is a literary source; the goal is a reading lookup. Retain and flag the Support-only repeated action sequence.',
'419':'Same GitLab dashboard/account-status operation. Dashboard timestamp/count variation does not define the requested profile status. Support-only action overlap retained.',
'272':'Same normalized full storefront initial tree and category/price requirement.',
'555':'Same GitLab dashboard, designated repository/folder/file and recent-post requirement; timestamp variation on unrelated dashboard project activity. The underlying forum snapshot cannot be independently certified.'}
def inspect(t):
    task=t['id'];rows=[];trees=[];acts={};visible={};hosts={};title_keys={}
    for role in ROLES:
        doc=load(HERE/'visible'/task/(role+'.json'));receipt=load(HERE/'source_receipts'/(task+'_'+role+'.json'));fs=t['checks'][role]['fingerprints']
        need(sha(HERE/'visible'/task/(role+'.json'))==receipt['visible_sha256'] and receipt['raw_sha256']==t['checks'][role]['raw_sha256'],'source integrity')
        steps=doc['steps'];initial=steps[0]
        tree=sc.tree(initial['axtree']);trees.append(Counter(re.sub(r', visible(?=,|$)','',tree,flags=re.M).splitlines()))
        st={'url':sc.hashed(sc.norm(initial['url'])),'tabs':sc.hashed([sc.norm(u) for u in initial['open_pages_urls']]),'tree':sc.hashed(tree),'title':sc.hashed(tree.splitlines()[0])}
        need(st==fs['start'] and sc.hashed(doc['goal'].strip())==fs['goal'] and sc.hashed(doc['seed'])==fs['seed'],'unbound context')
        events=[[s['num'],sc.norm(s['url']),[sc.norm(u) for u in s['open_pages_urls']],sc.tree(s['axtree']),sc.action(s['action']),sc.norm(s['last_action_error'] or '')] for s in steps]
        actions=[e[4] for e in events if e[4] is not None]
        acts[role]=sc.hashed(actions);visible[role]=sc.hashed(events)
        need(acts[role]==fs['action_sequence'] and visible[role]==fs['visible'],'trace hash')
        hosts[role]=sorted({urlsplit(u).hostname for s in steps for u in [s['url'],*s['open_pages_urls']] if u not in ('','about:blank') and not sc.SITES.fullmatch(urlsplit(u).hostname or '')})
        rows.append(dict(role=role,goal_sha256=fs['goal'],start=st,seed_sha256=fs['seed'],steps=len(steps),events=sum(1+(s['action'] is not None) for s in steps),action_classes=dict(Counter(s.partition('(')[0] for s in actions))))
        if task=='webarena.67':
            s=next(s for s in steps if urlsplit(s['url']).path=='/f/books')
            headings=[z.split('heading ',1)[1].split(', visible')[0] for z in sc.tree(s['axtree']).splitlines() if 'heading ' in z][:11]
            need(len(headings)==11 and '/f/books' in headings[0],'target forum titles')
            title_keys[role]=key(headings)
    if title_keys:need(len(set(title_keys.values()))==1,'different target forum rankings')
    u=trees[0];i=trees[0]
    for tr in trees[1:]:u=u|tr;i=i&tr
    pairs=[[a,b] for j,a in enumerate(ROLES) for b in ROLES[j+1:] if acts[a]==acts[b]]
    need(len(set(visible.values()))==4 and all(t['joint_gates'][k] for k in ('goal','seed','start_url','start_tabs','start_title','distinct_raw','indexed_once_all_four')),'structural or duplicate defect')
    admitted=task!='webarena.683'
    return {'task':task,'rank':t['rank'],'template_id':t['template_id'],'admitted':admitted,'ordinary_goal':doc['goal'],'scope_context_rationale':NOTES[task.split('.')[1]],'historical_strict':t['status']=='structurally_verified','start_line_multiset_delta':sum((u-i).values()),'all_first_ten_target_post_hashes':title_keys,'external_hosts':hosts,'identical_action_pairs':pairs,'query_action_overlap':any('Q1' in pair for pair in pairs),'role_evidence':rows}
def main():
    verify('source_plan.lock.json');ts=load(A/'status.json')['tasks'];rows=[inspect(t) for t in ts]
    save(HERE/'eligibility.json',{'registered_count':10,'admitted_count':sum(r['admitted'] for r in rows),'tasks':rows})
    seal('eligibility.lock.json',[HERE/'source_plan.lock.json',HERE/'admit.py',HERE/'eligibility.json']+list((HERE/'visible').glob('*/*.json'))+list((HERE/'source_receipts').glob('*.json'))+list((HERE/'transfer_attempts').glob('*.json')))
    print('admission',[(r['task'],r['admitted']) for r in rows])
if __name__=='__main__':main()
