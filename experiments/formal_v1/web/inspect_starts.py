"""Inspect start and host discrepancies only, never labels or post-start action text."""
from obtain import *
from collections import Counter
for t in load(A/'status.json')['tasks']:
    paths=[HERE/'visible'/t['id']/(r+'.json') for r in ROLES]
    if not all(p.exists() for p in paths):continue
    rs=[load(p) for p in paths]
    print(t['id'],rs[0]['goal'].strip(),rs[0]['steps'][0]['url'])
    trees=[Counter(re.sub(r', visible(?=,|$)','',sc.tree(r['steps'][0]['axtree']),flags=re.M).splitlines()) for r in rs]
    u=trees[0];i=trees[0]
    for x in trees[1:]:u=u|x;i=i&x
    ds=list((u-i).elements())
    print('start differences',len(ds),str([s.strip()[:130] for s in ds[:7]])[:580])
    print('extra hosts',sorted({urlsplit(u).hostname or '' for r in rs for s in r['steps'] for u in [s['url'],*s['open_pages_urls']] if u not in ('','about:blank') and not sc.SITES.fullmatch(urlsplit(u).hostname or '')}))
