"""Project just two newly registered Supports; compare with hash-bound projected old evidence."""
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path
import json,sys
from register import HERE,BASE,TASK,run,audit
sys.path.insert(0,str(BASE/'support'));import project,projection
REG='6376a4427b0ce51533dfb171342672561fb3587411a3217fe09b4de37d888d18'

def loadreg():
    b=(HERE/'registration.lock.json').read_bytes();assert audit.h(b)==REG;return json.loads(b)
def oldcase(reg):
    b=(BASE/'support'/'cases'/(TASK+'.json')).read_bytes();assert audit.h(b)==reg['old_support_case_sha256'];return json.loads(b)
def old_and_new(reg,new):return {r['role']:r for r in oldcase(reg)['roles']+new['roles']}

def shape(r):
    anchors={a['id'] for a in r['public_prompt_anchors']};first=min(anchors,default=-1)
    return [(e['type'],e['kind'],tuple(e.get('public_operation_vocabulary_matches',[]))) for e in r['events'] if e['id']>first and e['source_native']!='user' and e['kind'] not in projection.BOUNDARY and not (e['type']=='observation' and e['id'] in anchors)]

def generate():
    reg=loadreg();ret=oldcase(reg);pb=project.fetch(project.binding(TASK,'prompt',reg['prompt']));prompt=pb.decode();assert audit.h(pb)==ret['prompt_sha256'];new=[];sigs={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={s:pool.submit(project.support,TASK,s,reg['roles'][s],prompt) for s in ['S4','S5']}
        for s,job in jobs.items():
            r,g=job.result();new.append(r);sigs[s]=g;assert shape(r)==g['shape']
    out={'registration_sha256':REG,'task':TASK,'roles':new,'prompt_sha256':audit.h(pb),'prompt_bytes':len(pb),'full_new_to_new_comparison':projection.compare(new,sigs),'source_cost_successful_sizes':sum(r['source']['size'] for r in new)+len(pb),'fresh_query_or_evaluation_reads':0}
    audit.store(HERE/'new_support_structure.json',audit.encode(out))

def analyze(reg,dat):
    roles=old_and_new(reg,dat);rows={};pairs={};old=oldcase(reg)
    exact_heuristic={tuple(v['roles']):v for v in old['duplicate_comparisons']+dat['full_new_to_new_comparison']}
    for s,r in roles.items():
        es=r['events'];ops=[e for e in es if e['type']=='action' and e['kind'] not in projection.BOUNDARY];
        obs=[e for e in es if e['type']=='observation'];paired=[e['cause'] for e in obs if e['bound_prior_compatible_action'] and e['content_bytes']>0]
        rows[s]={'role':s,'provider':reg['roles'][s]['provider'] if s in reg['roles'] else next(t['roles'][s]['provider'] for t in json.loads((BASE/'manifest.json').read_bytes())['tasks'] if t['task']==TASK),'source_git_blob':r['source']['blob'],'source_bytes':r['source']['size'],'observed_events':len(es),'action_kinds':[e['kind'] for e in es if e['type']=='action'],'tool_action_count':len(ops),'paired_nonempty_native_receipts':len(paired),'all_observed_tools_paired':bool(ops) and all(paired.count(e['id'])==1 for e in ops),'all_events_strictly_paired':r['each_observed_tool_has_one_nonempty_receipt'],'unpaired_tool_ids':[e['id'] for e in ops if paired.count(e['id'])!=1],'unbound_observation_ids':[e['id'] for e in obs if not e['bound_prior_compatible_action']],'explicit_finish':r['explicit_terminal_finish'],'last_event':r['last_native_event'],'all_prompt_lines_located':bool(r['public_prompt_anchors']),'prompt_readback_ids':[a['id'] for a in r['public_prompt_anchors']],'post_prompt_segment_count':len(shape(r)),'normalized_visible':r['ordered_normalized_visible_sha256']}
    for a,b in combinations(roles,2):
        x,y=shape(roles[a]),shape(roles[b]);full=exact_heuristic.get((a,b));pairs[(a,b)]={'roles':[a,b],'normalized_visible_equal':rows[a]['normalized_visible']==rows[b]['normalized_visible'],'raw_action_kinds_equal':rows[a]['action_kinds']==rows[b]['action_kinds'],'post_prompt_shapes_identical':x==y,'post_prompt_route_similarity':round(SequenceMatcher(None,x,y,autojunk=False).ratio(),4),'full_prior_heuristic':full,'missing_cross_lane_lexical_reason':None if full else 'original token shingle sets were not retained; exact ordered shape and normalized digest are available'}
    def subsets(strict):
        out=[]
        for trio in combinations(sorted(rows),3):
            good=all(rows[s]['all_prompt_lines_located'] and rows[s]['post_prompt_segment_count']>0 and rows[s]['explicit_finish'] and rows[s]['all_observed_tools_paired'] and (not strict or rows[s]['all_events_strictly_paired']) for s in trio)
            if good and len({tuple(rows[s]['action_kinds']) for s in trio})==3:out.append(list(trio))
        return out
    return {'registration_sha256':REG,'task':TASK,'role_evidence':rows,'pair_evidence':list(pairs.values()),'candidate_three_distinct_actions_finished_locally_paired':subsets(False),'candidate_three_distinct_actions_finished_all_events_strict':subsets(True),'original_three_qualify_under_registered_rule':['S1','S2','S3'] in subsets(False),'first_eligible_by_registered_order':next(iter(subsets(False)),None),'successful_downloaded_bytes':dat['source_cost_successful_sizes'],'new_support_git_objects':2,'new_model_calls_queries_results_or_tasks':0}
if __name__=='__main__':
    if sys.argv[1:]==['--fetch']:generate()
    else:assert len(sys.argv)==1
    reg=loadreg();data=json.loads((HERE/'new_support_structure.json').read_bytes());result=analyze(reg,data);audit.store(HERE/'repair.json',audit.encode(result));print([(s,v['explicit_finish'],v['all_observed_tools_paired'],v['all_events_strictly_paired'],len(v['action_kinds'])) for s,v in result['role_evidence'].items()]); print(result['candidate_three_distinct_actions_finished_locally_paired'])
