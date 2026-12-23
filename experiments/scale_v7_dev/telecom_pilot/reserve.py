"""Status-only grouping for possible future estimation; never reads a reserved trajectory."""
from fractions import Fraction
from itertools import combinations
from freeze import HERE, read, dump, parse, coarse, groups

def main():
    q=read(HERE/'queue.lock.json')
    old=set(q['exposed_earlier_scope']); recent={t['source_task']for t in q['development']}; reserve=set(q['held_out_metadata_only'])
    allids=sorted(old|recent|reserve)
    fs={t:set(parse(t)['components'])for t in allids}
    cs={t:set(map(coarse,f))for t,f in fs.items()}
    edges=[];near={t:set()for t in reserve}
    for a,b in combinations(allids,2):
        same=cs[a]==cs[b];j=Fraction(len(fs[a]&fs[b]),len(fs[a]|fs[b]))
        if same or j>=Fraction(3,4):
            edges.append((a,b))
            for x,y in ((a,b),(b,a)):
                if x in reserve and y in (old|recent):
                    near[x].add(y)
    comps=groups(allids,edges)
    oldcomp=set().union(*(set(g)for g in comps if (old|recent).intersection(g)))
    direct={t for t in reserve if near[t]};connected=reserve&oldcomp
    out={'source':'queue.lock.json only; no labels or retained simulation contents','candidate_ids':len(reserve),
         'direct_neighbor_of_any_dev':sorted(direct),'chained_only_neighbor_of_any_dev':sorted(connected-direct),'separate_components':sorted(reserve-connected),
         'counts':{'direct':len(direct),'chained_only':len(connected-direct),'separate':len(reserve-connected)},
         'relation':'Edge defined globally, including across service prefixes, by raw Jaccard >=.75 or equal coarse token set. A connected-component proxy can chain; broad reserve can estimate related configurations, separate components better support a stricter configuration-transfer estimate. Neither gives independence or a formal holdout before source, methods, policy and analysis are fixed.'}
    dump(HERE/'reserve_status.json',out);print(out['counts'])
if __name__=='__main__':main()
