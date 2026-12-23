from replay import D,ROOT,V8,load,write
from verifier import digest
from collections import Counter
import argparse

def compare():
    rows=[r for r in load(D/'natural_replays.json') if r['arm']=='v8_candidate_pair']
    rows_by_query={r['query']:r for r in rows}
    scope=load(ROOT/'scale_v10_dev/source_scope/endpoint_states.json')['rows']
    previous={r['query']:r for r in load(V8/'corrected/replays.json') if r['arm']=='candidate'}
    checked=[]
    for prior in scope:
        q=prior['query'];curr=rows_by_query[q];v8=previous[q]; hist=prior['cohort']
        checked.append({'task':curr['task'],'query':q,'historical_selection':hist,'v10_source_R':prior['strict_inclusive_state'],'v8_R':v8['endpoint_states']['R'],'v11_R':curr['endpoint_states']['R'],'event_source_ids':[c['event'] for c in prior['claims'] if c['relationship_to_source']=='direct_contradiction'],'v11_witnesses':[c['event'] for c in curr['claims'] if c['relation']=='counterexample']})
    full=[]
    for q,r in rows_by_query.items():
        a=previous[q]['endpoint_states']['R']; b=r['endpoint_states']['R']
        if a or b:full.append({'task':r['task'],'query':q,'v8_R':a,'v11_R':b,'union_R':'violated','additive_witness_only':bool(b and not a)})
    return {'rows_with_either_program_R':full,'all_existing_v10_selected_source_cases':checked,'historical_scope_joined_only_after_replay':True,'v9_scope':'Previously published rule_checks/scope_11 early historical false-negative sample had no production adjudicator. It already separated operation/report, funding routes and identity. Source provenance and scope logic overlap it; no equivalent endpoint prediction is invented for v9.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--write',action='store_true');a=p.parse_args();o=compare()
    if a.write:write(D/'attribution.json',o)
    else:assert load(D/'attribution.json')==o
