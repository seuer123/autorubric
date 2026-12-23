"""Pick intact fault-component neighborhoods using task IDs only, before downloading study traces."""
from pathlib import Path
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
SCOPE = EXP / 'scale_v6_dev/telecom_scope'
INV = EXP / 'scale_v6_dev/telecom_inventory'
sys.path.insert(0, str(SCOPE))
from family_audit import parse, read, h, dump
from structural_sensitivity import coarse

def sha(p): return h(p.read_bytes())
def uid(prefix, key): return prefix + '-' + h((prefix + '|' + key).encode())[:18]
def groups(tasks, edges):
    parent = {t:t for t in tasks}
    def root(t):
        while parent[t] != t:
            t, parent[t] = parent[t], parent[parent[t]]
        return t
    for a,b in edges:
        parent[root(a)] = root(b)
    d = defaultdict(list)
    for t in tasks: d[root(t)].append(t)
    return list(d.values())

def fill(units, previous, prefixes):
    dp = {(0,0,0): []}
    for unit in sorted(units, key=lambda u:h(('telecom-v7-unit|'+'\n'.join(sorted(u))).encode())):
        if previous.intersection(unit): continue
        ct = Counter(parse(t)['prefix'] for t in unit)
        inc = [ct[p] for p in prefixes]
        for pos,chosen in list(dp.items()):
            key = tuple(x + y for x,y in zip(pos,inc))
            if max(key) <= 4 and key not in dp: dp[key] = chosen + [unit]
    return dp.get((4,4,4))

def main():
    old = {r['task_id'] for r in read(SCOPE/'support_plan.json')['rows']}
    ids = sorted(read(INV/'census.json')['admissible_task_ids'])
    assert len(old)==6 and len(ids)==114 and old <= set(ids)
    features = {t: set(parse(t)['components']) for t in ids}
    prefixes = sorted({parse(t)['prefix'] for t in ids})
    coarse_sets = {t:frozenset(map(coarse,x)) for t,x in features.items()}
    scores = {(a,b):Fraction(len(features[a]&features[b]),len(features[a]|features[b])) for a,b in combinations(ids,2)}
    same = [k for k in scores if coarse_sets[k[0]]==coarse_sets[k[1]]]
    for threshold in [Fraction(-1)]+sorted(set(scores.values())):
        units = groups(ids,same+[k for k,v in scores.items() if v>threshold])
        selected = fill(units,old,prefixes)
        if selected: break
    assert selected
    new = {t for g in selected for t in g}; reserve=set(ids)-new-old
    def stats(target,within):
        edges={k:v for k,v in scores.items() if ((k[0] in new and k[1] in target) or (k[1] in new and k[0] in target)) and
               (within=='all' or (parse(k[0])['prefix']==parse(k[1])['prefix'])==(within=='same_prefix'))}
        high=[(a,b) for (a,b),v in edges.items() if v>=Fraction(3,4)]
        return {'pairs':len(edges),'maximum_exact_jaccard':str(max(edges.values())) if edges else None,
                'edges_ge_0.75':len(high),'identical_coarse_sets':sum(coarse_sets[a]==coarse_sets[b] for a,b in edges)}
    stats_dict={s:{w:stats(t,w) for w in ('all','same_prefix','cross_prefix')}for s,t in [('old6',old),('reserve96',reserve)]}
    assert len(new)==12 and len(reserve)==96 and not new & old
    rule=read(HERE/'protocol.json')
    records=[]
    for task in sorted(new,key=lambda t:h(('telecom-v7-task|'+t).encode())):
        p=parse(task)['prefix']
        records.append({'source_task':task,'domain':'telecom','prefix':p,'family':uid('fg',','.join(sorted(coarse_sets[task]))),
                        'task_alias':uid('t',task)})
    files=[INV/'index.json',INV/'census.json',INV/'delivery.lock.json',SCOPE/'support_plan.json',SCOPE/'families.json',
           SCOPE/'family_sensitivity.json',SCOPE/'release.sha256',SCOPE/'family_audit.py',SCOPE/'structural_sensitivity.py',HERE/'protocol.json',Path(__file__).resolve()]
    out={'stage':'prior-to-any-telecom-pilot-records','sources':{str(p.relative_to(EXP.parent)):sha(p)for p in files},
         'development':records,'exposed_earlier_scope':sorted(old),'held_out_metadata_only':sorted(reserve),
         'threshold_for_strictly_greater_edges':str(threshold),'selected_whole_groups':selected,
         'all_groups_at_split':len(units),'group_sizes':sorted(map(len,units),reverse=True),'cross_partition':stats_dict,
         'unique_coarse_global_sets':len(set(coarse_sets.values())),'labels_read':0}
    dump(HERE/'queue.lock.json',out)
    print('new',len(new),'reserve',len(reserve),'threshold',str(threshold),'units',list(map(len,selected)),stats_dict)
if __name__=='__main__':main()
