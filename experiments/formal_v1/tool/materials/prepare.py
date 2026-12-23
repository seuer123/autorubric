"""Status-only build and reconstruction from the four pinned local archives."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[2]
REPO = EXP.parent
V1 = EXP / 'scale_v1/tool'
V2 = EXP / 'scale_v2_dev'
COHORT = EXP / 'scale_v3_dev/next_cohort'
sys.path[:0] = [str(COHORT), str(V2/'admission/tool')]
# Import by file path because this entry point and historical prepare.py share a name.
import importlib.util
source_spec = importlib.util.spec_from_file_location('frozen_cohort_projection', COHORT/'prepare.py')
previous = importlib.util.module_from_spec(source_spec)
source_spec.loader.exec_module(previous)
from call_linkage_diagnostic_v2 import trace_checks
from build_materials import allowed_records
from freeze import read, sha, store
v1 = previous.v1
CAP = EXP/'scale_v4/holdout_capacity.json'
STRUCT = V2/'admission/tool/structure.json'
DEV = EXP/'scale_v3_dev/development_registry.json'
SOURCE = V1/'source_manifest.json'
FAMILY = V1/'family_registry.json'
ORIGIN_ENDPOINTS = V1/'generation'/((read(V1/'development.json')[0])+'.json')
PINS = {CAP:'663370512a3422b47c4d1258d0d4af060c089f0fd139131ea9f827457b202934',
        STRUCT:'bf1bfc26ad26dbfc25ff42aed2cc713bd785c7fc63105d9dd5a8419e04a810fd',
        DEV:'470f3e1d0d0df6f7d5cc9261b1b34f553b3fed8a0296773621eac25fa065559e'}
EXTRA = {'full_name':'person', 'street_address':'street', 'postal_code':'zip',
         'order_id':'order', 'order_ids':'order', 'reservation_id':'reservation',
         'reservation_ids':'reservation', 'contact_email':'email', 'family_name':'surname',
         'given_name':'given', 'last_four_digits':'cardending', 'card_number':'card'}
ENDING = re.compile(r'(?i)(ending\s+(?:in\s+)?|last four(?: digits)?(?: are| is)?\s+)([0-9]{4,})')
INTRO = re.compile(r"\b(?:[Mm]y name is|[Nn]ame is|[Tt]his is)\s+([A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?(?:\s+[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?){0,2})")
PRIVATE_MARKUP = re.compile(r'<(?:antml:)?(thinking|reasoning)>.*?</(?:antml:)?\1>', re.I|re.S)
SUPPORT_TOOLS = {'id','role','text','tool','arguments','result'}
MASK = '[private reasoning omitted]'

def need(ok, code):
    if not ok:
        raise ValueError(code)

def hfile(p):
    return sha(p.read_bytes())

def opaque(scope, *parts):
    return sha('|'.join(('formal-tool-blind-v1',scope,*map(str,parts))).encode())[:18]

def safe_events(events):
    out = []
    for old in events:
        e = dict(old)
        if e.get('tool') == 'think':
            if e['role'] == 'assistant':
                e['arguments'] = {'content':MASK}
            else:
                e['result'] = MASK
        if 'text' in e:
            e['text'] = PRIVATE_MARKUP.sub(MASK,e['text'])
        out.append(e)
    return out

class Scrubber(v1.Redactor):
    def collect(self,item,field=''):
        # v1 handles structured identities, address components, user/payment tokens and emails.
        super().collect(item,field)
        if isinstance(item,str):
            if field in EXTRA:
                self.add(item,EXTRA[field])
            for match in INTRO.finditer(item):
                for part in match[1].split():
                    self.add(part,'person')
            for match in ENDING.finditer(item):
                self.add(match[2],'cardending')
        elif isinstance(item,list) and field in EXTRA:
            for s in item:
                if isinstance(s,str):
                    self.add(s,EXTRA[field])

def neutral(events):
    # Role- and task-independent normalized visible content. Closed private thoughts do not distinguish recordings.
    return v1.sha([{k:v for k,v in e.items() if k!='id'} for e in safe_events(events)])

def project(role_alias,raw,task):
    ev = safe_events(raw)
    scrub = Scrubber(task)
    scrub.collect(ev)
    scrub.compile()
    data = []
    c = Counter()
    for old in ev:
        # IDs, role and function names are structural and never pass through text substitutions.
        e = {k:(scrub.render(v) if k in ('text','arguments','result') else v) for k,v in old.items()}
        need(set(e)<=SUPPORT_TOOLS and set(e)==set(old), 'event shape')
        if e.get('role')=='assistant':
            if e.get('tool'):
                c['assistant_calls']+=1
                if old.get('text'):
                    need(bool(e.get('text')), 'coemitted assistant speech lost')
                    c['assistant_calls_with_public_text']+=1
                if e['tool']=='think':
                    need(e.get('arguments')=={'content':MASK},'reasoning leaked')
                    c['thinking_arguments_masked']+=1
            elif old.get('text'):
                need(bool(e.get('text')),'ordinary assistant speech lost')
                c['standalone_assistant_texts']+=1
        if e['role']=='tool':
            need('result' in e and 'arguments' not in e,'missing return')
            c['tool_receipts']+=1
            if e.get('tool')=='think':
                need(e['result']==MASK,'reasoning return leaked')
                c['thinking_receipts_masked']+=1
        if e['role']=='user' and e.get('text'):
            c['user_texts']+=1
        c['events']+=1
        data.append(e)
    need(len({e['id'] for e in data})==len(raw) and [e['id'] for e in data]==[e['id'] for e in raw], 'event order/identity')
    return {'trajectory_id':role_alias, 'events':data}, c

def bundle(destination,cache):
    for p,digest in PINS.items():
        need(hfile(p)==digest,'source pin')
    capacity,structure,prior=read(CAP),read(STRUCT),read(DEV)
    for name,digest in capacity['input_sha256'].items():
        need(hfile(EXP/name)==digest,'capacity lineage')
    tasks=capacity['rows']
    fixed={r['id']:r for r in structure['rows']}
    old={r['task_id'] for r in prior['used_tasks']}
    old_families={r['family_id'] for r in prior['used_tasks']}
    fam={r['task_id']:r for r in read(FAMILY)['tasks']}
    target={x['task_id'] for x in tasks}
    need(len(tasks)==len(target)==47 and set(fixed)==target and len(old)==54 and not (target&old),'task registry')
    need([t['rank'] for t in tasks]==list(range(1,48)),'task rank')
    need(not ({x['family'] for x in tasks}&old_families),'development family overlap')
    manifests={Path(r['path']).name:r for r in read(SOURCE)}
    names={r['sha256']:n for n,r in manifests.items()}
    need(len(names)==4,'source archives')
    oscen,old_fps,old_identity,groups,sizes=previous.all_runs(cache,old,target,manifests)
    old_scenarios=set.union(*oscen.values())
    # Additional canonical duplicate tests. Decode only visible task/trial/traj for known development IDs.
    old_neutral=set()
    for name,meta in manifests.items():
        service=name.removesuffix('.json').rsplit('-',1)[1]
        numbers={int(t.rsplit('-',1)[1]) for t in old if t.split('-')[1]==service}
        for _,record,_ in allowed_records((cache/name).read_bytes(),numbers):
            old_neutral.add(neutral(v1.without_origin_fields(record['traj'])))
    ep = read(ORIGIN_ENDPOINTS)['endpoints']
    need(set(ep)=={'C','R'},'endpoint specification')
    totals={r:Counter() for r in ('support','query')}
    files={};index=[];provenance=[];seen_scenarios=set();seen_vis=set();seen_native=set()
    projected=Counter();new_on_old=0;role_files={'generation':[],'reference':[]}
    def packet(path,data,role):
        dest=destination/path;store(dest,data)
        files[path]=hfile(dest);n=dest.stat().st_size;role_files[role].append(n)
        return {'path':path,'sha256':files[path],'bytes':n}
    for item in tasks:
        task=item['task_id']; rec=fixed[task]
        need(item['supports_eight_plus_two'] and not item['structural_exclusions'] and
             fam[task]['split']=='reserve' and fam[task]['group_status']=='family_holdout_candidate' and
             item['family']==rec['family']==fam[task]['family_id'],'not heldout')
        by={(r['meta']['file'],r['index'],r['trial']):(model,r) for model,ls in groups[task].items() for r in ls}
        ordered={'support':[],'query':[]}
        c={role:iter(rec[role+'_trace_hashes']) for role in ordered}
        for loc in rec['source_record_locators']:
            role=loc['role'];pair=by[names[loc['source_file_sha256']],loc['archive_index'],loc['source_trial_index']]
            need(pair[1]['signature']==next(c[role]),'frozen original trace mismatch')
            ordered[role].append(pair)
        need(all(next(it,None) is None for it in c.values()) and
             len(ordered['support'])==4 and len(ordered['query'])==2,'original order')
        for x in item['added']:
            model,r=by[x['file'],x['index'],x['trial']]
            need((model,r['signature'],r['meta']['native_sha256'])==(x['model'],x['visible_sha256'],x['native_sha256']),'added trace mismatch')
            ordered['support'].append((model,r))
        need(len(ordered['support'])==8 and len(ordered['query'])==2,'role count')
        need(not ({r['trial'] for _,r in ordered['query']} & {r['trial'] for _,r in ordered['support']}),'split trial')
        role_models={k:dict(Counter(m for m,_ in ls)) for k,ls in ordered.items()}
        need(role_models['support']==item['support_by_source_model'] and sorted(role_models['query'].values())==[1,1],'model allocation')
        sc={r['meta']['scenario_sha256'] for ls in ordered.values() for _,r in ls}
        need(len(sc)==1 and not sc&(seen_scenarios|old_scenarios),'scenario identity')
        seen_scenarios.update(sc)
        bid='t-'+opaque('task',task)
        task_index={'rank':item['rank'],'source_task':task,'family':item['family'],'task_alias':bid,'source_scenario_opaque_sha256':next(iter(sc)),
                    'source_model_counts':role_models,'generation':{},'reference':[]}
        pool=[];queries=[];pol=None
        for role in ('support','query'):
            for j,(model,r) in enumerate(ordered[role],1):
                record=r['record'];fp,flags=trace_checks(record)
                reused=not flags.pop('no_completed_call_id_reuse')
                need(fp==r['signature'] and r['complete'] and all(flags.values()), 'linkage')
                need(fp not in seen_vis|old_fps and r['meta']['native_sha256'] not in seen_native,'original identity collision')
                seen_vis.add(fp);seen_native.add(r['meta']['native_sha256'])
                policy=v1.policy_lines(record['traj'][0]['content'].strip())
                need([v1.sha(policy)]==rec['policy_hashes'] and (pol is None or pol==policy),'policy provenance')
                pol=policy
                raw=v1.without_origin_fields(record['traj'])
                nf=neutral(raw);projected[nf]+=1;new_on_old+=nf in old_neutral
                trace_id=f'S{j:02}' if role=='support' else 'current'
                trace,cnt=project(trace_id,raw,task)
                (pool if role=='support' else queries).append(trace)
                totals[role].update(cnt);totals[role]['executions']+=1
                totals[role]['completed_call_id_reuse_executions']+=reused
                provenance.append(dict(task_alias=bid,role=role,ordinal=j,source_file_sha256=manifests[r['meta']['file']]['sha256'],
                                       archive_index=r['index'],trial=r['trial'],model=model,visible_source_sha256=fp,
                                       source_record_sha256=r['meta']['native_sha256'],neutral_visible_sha256=nf,
                                       role_projection_sha256=v1.sha(trace),scope='original' if role=='query' or j<=4 else 'frozen addition'))
        opening=next(e for e in pool[0]['events'] if e['role']=='user' and e.get('text'))
        g={'task_id':bid,'objective':opening['text'],'policy':pol,'endpoints':ep,'support_pool':pool}
        task_index['generation']=packet('generation/'+bid+'.json',g,'generation')
        task_index['generation_objective_source']={'support':pool[0]['trajectory_id'],'event':opening['id']}
        for j,q in enumerate(queries,1):
            aid='q-'+opaque('single-query',task,j)
            task_index['reference'].append({'ordinal':j,'blind_query_alias':aid,**packet(
                'reference/'+aid+'.json',{'policy':pol,'endpoints':ep,'query':q},'reference')})
        index.append(task_index)
    repeated=sum(n-1 for n in projected.values() if n>1)
    need(len(seen_native)==len(seen_vis)==470 and len(index)==47 and len(files)==141,'planned coverage')
    counts={k:{'packets':len(v),'min_bytes':min(v),'max_bytes':max(v),'sum_bytes':sum(v)} for k,v in role_files.items()}
    sources={str(p.relative_to(REPO)):hfile(p) for p in [CAP,STRUCT,DEV,SOURCE,FAMILY,ORIGIN_ENDPOINTS,
        COHORT/'prepare.py',COHORT/'freeze.py',V1/'build_sample.py',V2/'materials/build_materials.py',
        V2/'admission/tool/call_linkage_diagnostic_v2.py',V2/'admission/tool/audit.py',REPO/'scripts/import_tau.py',Path(__file__).resolve()]}
    store(destination/'role_index.json',{'tasks':index})
    store(destination/'source_roles.json',{'rows':provenance})
    status={'scope':'Role-isolated unjudged formal candidate materials. No outcome, reward, expected action or reference opened; no model call.',
            'tasks':len(index),'families':len({x['family'] for x in tasks}),'development_ids_compared':len(old),
            'development_visible_runs_compared':len(old_identity),'development_distinct_visible_hashes':len(old_fps),
            'development_unique_reasoning_scrubbed_transcripts':len(old_neutral),'original_roles_changed':0,
            'task_id_overlap':0,'family_overlap':0,'opaque_scenario_collision':0,'original_normalized_trace_collisions_within_or_with_development':0,
            'independent_native_records':len(seen_native),'independent_original_normalized_transcripts':len(seen_vis),
            'reasoning_scrubbed_role_neutral_duplicate_excess_within_formal':repeated,
            'reasoning_scrubbed_role_neutral_overlaps_with_development':new_on_old,
            'source_policy_segment_hash_confirmations':len(provenance),'packet_sizes':counts,'events_by_role':totals,
            'source_archives':{n:{'sha256':m['sha256'],'git_commit':m['commit_sha'],'bytes':sizes[n]} for n,m in manifests.items()},
            'source_hashes':sources,'model_calls':0,'new_downloads':0,
            'independence':'Same historical scenario and shared policy per task. Two Query come from different recorded source model families, with all their trial ordinals excluded from Support. This is not independence between tasks, between readers, from future model pretraining or from source simulator policy/version drift. The source task payload is byte-hashed opaquely for duplicate checks and never deserialized.'}
    store(destination/'status.json',status)
    for f in ('role_index.json','source_roles.json','status.json'):
        files[f]=hfile(destination/f)
    store(destination/'materials.lock.json',{'stage':'formal-tool-role-packets-preinference','files':files,'sources':sources})
    return status

def reconstruct(cache):
    lock=read(HERE/'materials.lock.json')
    for name,digest in lock['files'].items():
        need(hfile(HERE/name)==digest,'stored artifact mismatch')
    for name,digest in lock['sources'].items():
        need(hfile(REPO/name)==digest,'source dependency mismatch')
    with tempfile.TemporaryDirectory() as temp:
        again=Path(temp)
        bundle(again,cache)
        need((again/'materials.lock.json').read_bytes()==(HERE/'materials.lock.json').read_bytes(),'reconstruction mismatch')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['build','verify'])
    p.add_argument('--cache',type=Path,default=previous.DEFAULT)
    a=p.parse_args()
    try:
        if a.action=='build':
            out=bundle(HERE,a.cache)
        else:
            reconstruct(a.cache)
        print('OK',a.action,'47 generation packets, 94 independent single-Query reference packets;',hfile(HERE/'materials.lock.json'))
    except Exception as exc:
        # Never echo source snippets on failure.
        import traceback
        print('Failed',type(exc).__name__,'at',[(Path(f.filename).name,f.lineno) for f in traceback.extract_tb(exc.__traceback__)][-5:])
        raise SystemExit(1) from None
