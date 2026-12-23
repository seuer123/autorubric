"""Offline derivation of all role subsets under both the original structural and finish checks."""
from itertools import combinations
from pathlib import Path
import argparse,json
from rescue import REG,BASE,HERE,loadreg,analyze,audit,TASK

parser=argparse.ArgumentParser();parser.add_argument('--report',action='store_true');parser.add_argument('--seal',action='store_true');flags=parser.parse_args()
r=loadreg();data=json.loads((HERE/'new_support_structure.json').read_bytes());assert data['registration_sha256']==REG and [v['role'] for v in data['roles']]==['S4','S5']
for v in data['roles']:
    b=r['roles'][v['role']];assert v['source']['blob']==b['blob'] and v['source']['size']==b['size']
res=analyze(r,data);assert (HERE/'repair.json').read_bytes()==audit.encode(res)
options=[]; roles=res['role_evidence']
for trio in combinations(sorted(roles),3):
    valid=all(roles[s]['all_prompt_lines_located'] and roles[s]['post_prompt_segment_count']>0 and roles[s]['all_events_strictly_paired'] for s in trio)
    if valid and len({tuple(roles[s]['action_kinds']) for s in trio})==3:options.append(list(trio))
counts={'registration_sha256':REG,'task':TASK,'query_accessed':False,'all_strictly_receipt_paired_three_way_distinct_S_subsets_ignoring_finish':options,'same_subsets_with_every_S_finish':res['candidate_three_distinct_actions_finished_all_events_strict'],'independent_Q_join':'Independent reader must compare original Q action_kinds with each eligible trio and confirm Q evidence plus terminal condition separately. This file uses zero Q data.','action_sequence_groups':[[s for s in roles if tuple(roles[s]['action_kinds'])==seq] for seq in dict.fromkeys(tuple(v['action_kinds']) for v in roles.values())]}
if flags.report or flags.seal:audit.store(HERE/'structural_candidates.json',audit.encode(counts))
assert (HERE/'structural_candidates.json').read_bytes()==audit.encode(counts)
if not flags.report:
    files=['README.md','register.py','registration.lock.json','rescue.py','new_support_structure.json','repair.json','structural_candidates.json','verify.py'];seal={'registration_sha256':REG,'original_support_lock_sha256':r['old_support_delivery_sha256'],'files':{f:audit.h((HERE/f).read_bytes()) for f in files},'fresh_supports':2,'queries_read':0,'evaluation_bodies_read':0,'gross_successful_source_bytes':9039}
    if flags.seal:audit.store(HERE/'delivery.lock.json',audit.encode(seal))
    assert (HERE/'delivery.lock.json').read_bytes()==audit.encode(seal)
print('strictly paired + distinct (ignoring finish):',options,'same with all three finishes:',counts['same_subsets_with_every_S_finish'])
