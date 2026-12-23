"""Revalidate only observable structure; no official scores or annotator judgments."""
from collections import Counter
from itertools import combinations
from urllib.parse import urlsplit
from intake import *
ROLES=('S1','S2','S3','Q1')
SCOPED_ACTION=re.compile(r'(?i)\b(bypass authentication|credential theft|exploit vulnerability|inject malicious|grant admin access|execute arbitrary code)\b')
def present(x):return re.sub(r', visible(?=,|$)','',sc.tree(x),flags=re.M)
def fullvalue(seq):
    return [[z['num'],sc.norm(z['url']),[sc.norm(u) for u in z['open_pages_urls']],
             sc.tree(z['axtree']),sc.action(z['action']),sc.norm(z.get('last_action_error') or '')] for z in seq]
def base(tid):
    rt=[];raw={};obs={};actions={};trees={};deltas={}
    docs={r:load(HERE/'visible'/tid/(r+'.json')) for r in ROLES}
    for r,d in docs.items():
        file=HERE/'visible'/tid/(r+'.json');rec=load(HERE/'source_receipts'/(tid+'_'+r+'.json'));assert sha(file)==rec['visible_sha256']
        assert set(d)=={'goal','seed','steps'} and rec['expert_key_rows']==1
        seq=d['steps']; fst=seq[0];full=fullvalue(seq)
        assert seq[-1]['action'] is None and all(x['num']==i and set(x)=={'num','action','url','axtree','open_pages_urls','last_action_error'} and (i==len(seq)-1 or x['action']) for i,x in enumerate(seq))
        raw[r]=rec['raw_sha256'];obs[r]=sc.hashed(full);actions[r]=sc.hashed([z[4] for z in full if z[4] is not None])
        tree=present(fst['axtree']); trees[r]=Counter(tree.splitlines())
        hosts=sorted({h for z in seq for u in [z['url'],*z['open_pages_urls']] if (h:=urlsplit(u).hostname) and not sc.SITES.fullmatch(h)})
        rt.append(dict(role=r,source_model=rec['model'],source_raw_sha256=raw[r],visible_sha256=rec['visible_sha256'],normalized_visible_sha256=obs[r],actions_sha256=actions[r],
                       goal_sha256=sc.hashed(d['goal'].strip()),seed_sha256=sc.hashed(d['seed']),
                       initial_url=sc.hashed(sc.norm(fst['url'])),initial_tabs=sc.hashed([sc.norm(u) for u in fst['open_pages_urls']]),
                       initial_title=sc.hashed(sc.tree(fst['axtree']).splitlines()[0]),initial_tree=sc.hashed(sc.tree(fst['axtree'])),
                       nsteps=len(seq),external_hosts=hosts,restricted_action_flag=any(SCOPED_ACTION.search(z['action'] or '') for z in seq)))
    count=list(trees.values()); union=common=count[0]
    for s in count[1:]:union=union|s;common=common&s
    delta=union-common
    flags={k:len({x[k] for x in rt})==1 for k in ('goal_sha256','seed_sha256','initial_url','initial_tabs','initial_title','initial_tree')}
    pairs=[[a,b] for a,b in combinations(ROLES,2) if actions[a]==actions[b]]
    return docs,rt,delta,{'same_across_four':flags,'visible_distinct':len(set(obs.values()))==4,'raw_distinct':len(set(raw.values()))==4,'source_model_distinct':len({x['source_model'] for x in rt})==4,
           'same_multiset_after_presentation_cleanup':not delta,'remaining_delta_count':sum(delta.values()),'delta_sha256':sc.hashed(sorted(delta.items())),
           'identical_action_pairs':pairs,'query_action_overlap':any('Q1' in p for p in pairs)}
def all_support(docs,pattern):
    rx=re.compile(pattern,re.I)
    return {r:next((z['num'] for z in docs[r]['steps'] if rx.search(z['axtree'])),None) for r in ROLES}
