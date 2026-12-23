"""Join only after the independent, anonymous source judgments have been sealed."""
from collections import Counter
from select_blind import D,ROOT,load,h,save

def unblind():
    l=load(D/'reading.lock.json')
    for n,d in l['files'].items():assert h(D/n)==d
    s=load(D/'selection.lock.json')
    for n,d in s['files'].items():assert h(D/n)==d
    cross=load(D/'crosswalk.json');src={r['blind_id']:r for r in load(D/'blind_decisions.json')['rows']}
    v10={r['query']:r for r in load(ROOT/'scale_v10_dev/source_scope/endpoint_states.json')['rows']}
    out=[]
    for c in cross['rows']:
        s=src[c['blind_id']]['state']
        chosen='unknown'
        if s is not None:
            correct=[arm for arm in ['coverage','route_evidence'] if (c[arm]=='violated')==(s=='violated')]
            chosen='both' if len(correct)==2 else correct[0] if correct else 'neither'
        prior=v10.get(c['query'])
        if prior:
            historical=load(ROOT/prior['source_path'])
            raw=load(ROOT/'formal_v1/tool/materials'/c['path'])
            # Old audit's standalone raw blind input projection differs by alias; compare literal policy and events.
            def policy(d): return d.get('policy',d.get('clauses'))
            def events(d): return d.get('events',d.get('query',{}).get('events'))
            equivalent=policy(historical)==raw['policy'] and events(historical)==raw['query']['events']
            prior_match=dict(raw_policy_and_events_equal=equivalent,strict_inclusive_state=prior['state'] if equivalent else None,stage='after_blind_lock_only')
        else:prior_match=None
        out.append({**{k:c[k] for k in ('task','query','blind_id','coverage','route_evidence','is_discordant')},'endpoint':'R','source_state':s,'binary_agreement':chosen,'earlier_source_sensitivity':prior_match})
    counts=dict(Counter(r['binary_agreement'] for r in out if r['is_discordant']))
    save(D/'results.json',{'eligible_pairs':cross['both_completed'],'missing_pairs':cross['discarded_missing'],'agreement_eligible':cross['agreement_eligible'],'discordances':cross['n_discordant'],'fixed_control_count':cross['n_controls'],'discordance_agreement_counts':counts,'rows':out})
if __name__=='__main__':unblind()
