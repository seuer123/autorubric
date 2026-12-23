"""Inspect only projected start diffs and navigated host/path identities; outputs contain no labels."""
from obtain import *
def bytask(task):
    docs={r:load(HERE/'visible'/task/(r+'.json'))for r in ROLES}
    starts={r:Counter(re.sub(r', visible(?=,|$)','',sc.tree(d['steps'][0]['axtree']),flags=re.M).splitlines())for r,d in docs.items()}
    vals=list(starts.values());union=vals[0];common=vals[0]
    for v in vals[1:]:union=union|v;common=common&v
    return docs,common,union-common
if __name__=='__main__':
    for p in sorted((HERE/'visible').glob('*')):
        if len(list(p.glob('*.json')))!=4:continue
        ds,b,delta=bytask(p.name)
        hs={h for d in ds.values()for s in d['steps']for u in [s['url'],*s['open_pages_urls']] if (h:=urlsplit(u).hostname)and not sc.SITES.fullmatch(h)}
        paths={r:sorted({urlsplit(s['url']).path for s in d['steps']}) for r,d in ds.items()}
        if any('/f/' in v for vs in paths.values()for v in vs):print('forums',{r:[v for v in vs if '/f/' in v][:6]for r,vs in paths.items()})
        print(p.name,'delta',sum(delta.values()),'external',sorted(hs),'example', [z.strip()[:90]for z,c in delta.items()][:6])
