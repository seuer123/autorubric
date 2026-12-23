"""Count multiple non-equivalent task family proxies from the released public ID grammar."""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import hashlib
import json
import re
from statistics import median,mean

HERE=Path(__file__).resolve().parent
INV=HERE.parent/'telecom_inventory'
def read(p):return json.loads(p.read_bytes())
def h(b):return hashlib.sha256(b).hexdigest()
def dump(dest,value):
    b=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
    if dest.exists():assert dest.read_bytes()==b
    else:dest.write_bytes(b)
def parse(t):
    m=re.fullmatch(r'\[([^]]+)\]([^\[\]]+)\[PERSONA:([^]]+)\]',t)
    assert m
    parts=m[2].split('|')
    assert all(parts) and len(parts)==len(set(parts))
    return {'prefix':m[1],'ordered_components':parts,'components':tuple(sorted(parts)),'persona':m[3]}
def clusters(ids,edges):
    parent={t:t for t in ids}
    def root(x):
        while parent[x]!=x:x,parent[x]=parent[x],parent[parent[x]]
        return x
    for a,b in edges:parent[root(a)]=root(b)
    sizes=Counter(root(t) for t in ids)
    return {'connected_components':len(sizes),'component_sizes':sorted(sizes.values(),reverse=True)}
def main():
    plan=read(HERE/'protocol.json')
    for n,d in plan['input_hashes'].items():assert h((INV/n).read_bytes())==d
    x=read(INV/'index.json');c=read(INV/'census.json')
    info={k:parse(k)for k in sorted(x['tasks'])}
    assert len(info)==114 and set(info)==set(c['admissible_task_ids'])
    groups=defaultdict(list)
    for t,v in info.items():groups[v['prefix']].append(t)
    summary={};sample=[];component_counts=Counter();duplicates=defaultdict(list)
    for t,r in info.items():
        component_counts.update(r['components']);duplicates[r['components']].append(t)
    for prefix,ids in sorted(groups.items()):
        ranked=sorted(ids,key=lambda t:h(('telecom-scope-v1|'+t).encode()))
        hist=Counter(info[k]['components']for k in ids);nearest={k:0. for k in ids}
        hits={.75:[],.90:[]};dist=Counter();pairsizes=[];one_edit=0
        for a,b in combinations(ids,2):
            i,j=set(info[a]['components']),set(info[b]['components'])
            sim=len(i&j)/len(i|j);pairsizes.append(sim);one_edit+=len(i^j)==1
            nearest[a]=max(nearest[a],sim);nearest[b]=max(nearest[b],sim)
            for th in hits:
                if sim>=th:hits[th].append((a,b))
        for t in ranked[:2]:
            slots=[s for s in x['tasks'][t]['slots'] if s['trial']==0]
            assert len(slots)==2
            for s in slots:
                r=read(INV/'receipts'/(s['id']+'.json'));assert r['trial']==0 and r['task_id']==t and r['role']=='Support'
                sample.append({'prefix':prefix,'task_id':t,'task_sha256':h(t.encode()),'persona':info[t]['persona'],'components':list(info[t]['components']),
                               'submission':s['submission'],'id':s['id'],'trial':0,'native_sha256':r['native_sha256'],'visible_sha256':r['visible_sequence_sha256'],
                               'url':r['source'],'native_bytes':r['native_bytes'],'receipt_sha256':h((INV/'receipts'/(s['id']+'.json')).read_bytes())})
        summary[prefix]={'ids':len(ids),'persona_counts':dict(Counter(info[t]['persona']for t in ids)),'distinct_component_combinations':len(hist),
                         'component_vocabulary':sorted({v for t in ids for v in info[t]['components']}),
                         'duplicate_ids_beyond_unique_component_sets':len(ids)-len(hist),
                         'sizes':dict(Counter(len(info[t]['components'])for t in ids)),'pair_denominator':len(pairsizes),
                         'one_component_symmetric_difference_pairs':one_edit,
                         'median_nearest_same_prefix_jaccard':median(nearest.values()),'mean_nearest_jaccard':mean(nearest.values()),
                         'thresholds':{str(v):{'near_pairs':len(z),'ids_with_at_least_one_neighbor':len(set(k for a,b in z for k in (a,b))),
                                               **clusters(ids,z)}for v,z in hits.items()}}
    cross=[z for z in duplicates.values()if len({info[k]['prefix']for k in z})>1]
    exact_by_prefix={p:len({info[k]['components'] for k in ids})for p,ids in groups.items()}
    result={'input_index_sha256':h((INV/'index.json').read_bytes()),'source_task_count':len(info),'service_prefix_count':len(groups),
            'distinct_prefix_plus_component_sets_ignoring_persona':sum(exact_by_prefix.values()),
            'distinct_component_sets_ignoring_service_and_persona':len(duplicates),'cross_prefix_exact_set_groups':len(cross),
            'cross_prefix_exact_set_task_ids':sum(map(len,cross)),'unique_components':len(component_counts),'component_frequencies':dict(component_counts),
            'repeated_prefix_component_groups':[{'prefix':p,'components':list(k),'personas':sorted(info[t]['persona'] for t in ids if info[t]['components']==k),'count':n}for p,ids in groups.items()for k,n in Counter(info[t]['components']for t in ids).items()if n>1],
            'by_prefix':summary,'interpretation':'Public author-defined prefix and persona-stripped component tokens are nested/overlapping proxies, not IID families or estimates of effective sample size. Single-link high-overlap clusters can chain; components can share tooling and rule paths even when their exact names differ.'}
    dump(HERE/'families.json',result);dump(HERE/'support_plan.json',{'design_sha256':h((HERE/'protocol.json').read_bytes()),'rows':sample,'total_source_bytes':sum(r['native_bytes']for r in sample)})
    assert len(sample)==12 and sum(r['native_bytes']for r in sample)<=20*2**20
    print('family proxies',result['distinct_prefix_plus_component_sets_ignoring_persona'],result['distinct_component_sets_ignoring_service_and_persona'],result['unique_components'])
    for k,d in summary.items():print(k,d['ids'],d['distinct_component_combinations'],d['one_component_symmetric_difference_pairs'],[(a,b['near_pairs'],b['connected_components'],b['ids_with_at_least_one_neighbor'])for a,b in d['thresholds'].items()])
    print('fixed Support-only objects',len(sample),'bytes',sum(r['native_bytes'] for r in sample))
if __name__=='__main__':main()
