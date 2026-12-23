"""Secondary, ID-metadata-only coarsening of explicitly named variants; never an outcome-based split."""
from collections import Counter,defaultdict
from itertools import combinations
from family_audit import HERE,INV,read,dump,parse
def coarse(s):
    if s.startswith('user_abroad_roaming_'):return 'abroad_roaming_variant'
    if s.startswith('break_app_') and 'permission' in s:return 'messaging_app_permission_variant'
    if s in ('break_apn_settings','break_apn_mms_setting'):return 'apn_configuration_variant'
    return s
def main():
    data={k:parse(k)for k in read(INV/'index.json')['tasks']};counts=Counter();rows=[]
    for service in sorted({r['prefix']for r in data.values()}):
        groups=defaultdict(list)
        for t,r in data.items():
            if r['prefix']==service:groups[tuple(sorted(set(map(coarse,r['components']))))].append(t)
        counts[service]=len(groups)
        for s,ids in groups.items():
            if len(ids)>1:rows.append({'prefix':service,'coarse_components':s,'members':sorted(ids)})
    names={v for r in data.values()for v in r['components']}
    pack={'prespecified':False,'role':'Exploratory explicit-name sensitivity only, specified after the primary metadata audit; no labels or trajectories used.',
          'merges':{s:coarse(s)for s in sorted(names)if s!=coarse(s)},'distinct_coarse_components':len(set(map(coarse,names))),
          'coarse_bundles_by_service':dict(counts),'distinct_prefix_plus_coarse_bundles':sum(counts.values()),
          'multi_id_groups':len(rows),'members_in_multi_id_groups':sum(len(x['members']) for x in rows),'groups':rows,
          'interpretation':'Does not merge contract-expiry with past-due billing, or SIM absent with SIM locked; those branch obligations may differ. Even this explicit grouping is a proxy.'}
    dump(HERE/'family_sensitivity.json',pack);print({k:v for k,v in pack.items()if k in ('coarse_bundles_by_service','distinct_prefix_plus_coarse_bundles','distinct_coarse_components','multi_id_groups','members_in_multi_id_groups')})
if __name__=='__main__':main()
