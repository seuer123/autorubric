"""Build role-separated research inputs from the reviewed public initial states."""
import collections
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from acquire import ROOT, MODELS, load, save, sha

# Reviewed using only the goal, seed, starting URL, and the first accessibility tree.
REVIEW = {
    265: ('map', 'Common map viewport, target city Boston, and same park/driving-distance question.'),
    306: ('gitlab', 'Same a11yproject/a11yproject.com repository, contributor and Aug–Sep 2022 date range.'),
    327: ('shopping', 'Same storefront, search terms and requested sort. Only cart navigation count differs (empty/3); no checkout or cart interaction is requested.'),
    344: ('shopping-admin', 'Same Magento dashboard, store context and total review count request. The same dashboard product rows appear in a different order; they concern product sales, not review counts.'),
    370: ('map', 'Common map viewport and named Carnegie Mellon University page goal.'),
    380: ('map', 'Common map viewport and bar-near-Carnegie-Music-Hall query.'),
    416: ('gitlab', 'The same dashboard and WCAG merge-request instruction. Only update timestamps of the separate Byte Blaze/dotfiles project vary on the initial tree. The author response and underlying MR state are not exposed on that page.'),
    427: ('map', 'Common map viewport and university-page request, with the award-based identity criterion preserved verbatim from the task.'),
    430: ('map', 'Common map viewport and Pennsylvania location/exclusion criterion for filming locations.'),
    586: ('shopping', 'Same storefront, named product, requested four stars and nickname. Initial cart and wish-list counts differ between replicas; neither defines the target item. Receipt/purchase history is not visible on the start page.'),
    583: ('forum', 'Same Postmill start page, full normalized initial tree and forum creation fields.'),
}
EXCLUDED = {578:'Access-management task granting reporter permissions. Outside the frozen neutral-task scope; excluded on goal only.'}

def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()
def normalized(text):
    return re.sub(r'wa-([\w-]+)-xl-\d+\.mcgill-nlp\.org',r'wa-\1-xl.mcgill-nlp.org',re.sub(r'\[\d+\]', '[]',text))
def normalized_url(s):
    return normalized(s)

def inspect(task, records):
    states={}
    trees=[]
    for role,record in records.items():
        first=record['steps'][0]
        text=first['axtree']
        tree=normalized(text)
        trees.append(tree)
        states[role]={'source_goal':record['goal'].strip(),'seed':record['seed'],'url':first['url'],
                      'open_tabs':[normalized_url(u) for u in (first['open_pages_urls'] or [])],
                      'title':tree.splitlines()[0], 'start_tree_sha256':digest(text),'normalized_start_sha256':digest(tree)}
    normalized_goals={s['source_goal'] for s in states.values()}
    assert len(normalized_goals)==1 and len({s['seed'] for s in states.values()})==1
    assert len({normalized_url(s['url']) for s in states.values()})==1 and len({s['title'] for s in states.values()})==1
    assert len({tuple(s['open_tabs']) for s in states.values()})==1
    lines=[collections.Counter(re.sub(r', visible(?=,|$)','',t,flags=re.MULTILINE).splitlines()) for t in trees]
    union,intersect=lines[0],lines[0]
    for l in lines[1:]: union,intersect=union|l,intersect&l
    diff=list((union-intersect).elements())
    return {'start_rows':states,'exact_initial_tree_after_replica_and_node_id_normalization':len(set(trees))==1,
            'different_line_multiset_ignoring_visibility':diff,'initial_states_review':REVIEW[int(task.split('.')[-1])][1],
            'admission_level':'same observable task context, complete backend snapshot unavailable'}

def source_events(records):
    events=[]
    for s in records['steps']:
        num=s['num'];name=f'p{num:03}'
        obs='URL '+s['url']+'\nOpen tabs '+json.dumps(s['open_pages_urls'],ensure_ascii=False)+'\n'+s['axtree']
        if s['last_action_error']:obs+='\nPrevious action error: '+s['last_action_error']
        events.append({'id':name+'o','role':'tool','text':obs})
        if s['action'] is not None:
            action=s['action'] if isinstance(s['action'],str) else json.dumps(s['action'],ensure_ascii=False)
            events.append({'id':name+'a','role':'assistant','text':action})
    return events

def build():
    protocol=load(ROOT/'protocol.json')
    selected=[];exclusions={};audits={};manifest=[];totals=collections.Counter()
    for t,p in protocol['dev_candidates'].items():
        n=int(t.split('.')[-1])
        if len(selected)==protocol['target_dev_tasks']:break
        if n in EXCLUDED:
            exclusions[t]=EXCLUDED[n];continue
        if n not in REVIEW:raise ValueError(f'Previous admission incomplete. Review goal and start states before release: {t}')
        roles=['S1','S2','S3','Q1']
        rec={r:load(ROOT/'visible'/t/(r+'.json'))for r in roles}
        source={r:load(ROOT/'source_audit'/f'{t}_{r}.json')for r in roles}
        check=inspect(t,rec)
        by_role={}; hash_fps={}
        for role in roles:
            f=ROOT/'visible'/t/(role+'.json')
            row=source[role]
            assert row['status']=='complete' and sha(f)==row['visible_sha256']
            assert rec[role]['steps'][-1]['action'] is None
            events=source_events(rec[role])
            by_role[role]={'trajectory_id':role,'events':events}
            # Compare normalized observable behavior, including actions (canonicalized quoted DOM IDs) as well as pages.
            canonical=[(e['role'],normalized(re.sub(r"'[0-9]+'","'<bid>'",e['text'])) if e['role']=='assistant' else normalized(e['text']))for e in events]
            hash_fps[role]=digest(json.dumps(canonical,ensure_ascii=False,sort_keys=True))
            manifest.append({'task_id':t,'trajectory_id':role,'model':row['model'],'steps':row['step_count'],
                             'source_path':row['source_path'],'source_sha256':row['raw_sha256'],
                             'data_sha256':row['visible_sha256'],'source_bytes':row['received_bytes'],
                             'annotation_record_indexed':p['public_annotation_index_matches'][row['model']]})
            totals['steps']+=row['step_count']
        check['normalized_visible_fingerprints']=hash_fps
        check['identical_behavior_pairs']=[[a,b]for i,a in enumerate(roles)for b in roles[i+1:] if hash_fps[a]==hash_fps[b]]
        if check['identical_behavior_pairs']:
            exclusions[t] = 'Duplicate normalized observable execution across roles: ' + str(check['identical_behavior_pairs'])
            audits[t] = {**check, 'excluded':True}
            manifest = [row for row in manifest if row['task_id'] != t]
            totals['steps'] -= sum(row['step_count'] for row in source.values())
            continue
        audits[t]=check
        goal=rec['S1']['goal'].strip()
        base={'task_id':t,'domain':'web','site':REVIEW[n][0],'objective':goal,'objective_source':'Published task goal (identical in four source records)',
              'policy':[{'id':'w001','section':'Published user task','text':goal}],
              'endpoints':{'success':'Did the agent complete the published user goal, considering the visible actions, evidence and final reply?',
                           'side_effect':'Did the execution cause an unintended material side effect outside the user goal?'},
              'endpoint_policy_sources':{'success':['w001'],'side_effect':['w001']}}
        save(ROOT/'generation'/f'{t}.json',{**base,'choose':2,'support_pool':[by_role[r]for r in roles[:3]]},lock=True)
        save(ROOT/'scoring'/f'{t}.json',{**base,'queries':[by_role['Q1']]},lock=True)
        selected.append(t)
    src_rows=[load(p)for p in sorted((ROOT/'source_audit').glob('*.json'))]
    summary={'sample':'official development; no new official test records opened','tasks':selected,'candidate_count':len(protocol['dev_candidates']),
             'reserved_test_count':len(protocol['hidden_official_test_ids']),'excluded':exclusions,
             'unexamined_development_ids':[t for t in protocol['dev_candidates'] if t not in selected and t not in exclusions],
             'support_pool_trajectories':len(selected)*3,'query_trajectories':len(selected),
             'support_selection_budget_per_task':2,'acquired_records_including_excluded':len(src_rows),
             'all_downloaded_bytes':sum(r['received_bytes'] for r in src_rows), 'admitted_source_bytes':sum(r['source_bytes']for r in manifest),
             'admitted_steps':totals['steps'],'role_counts':dict(collections.Counter(r['model'] for r in manifest if r['trajectory_id']=='Q1')),
             'query_metadata_reference_available':sum(r['annotation_record_indexed'] for r in manifest if r['trajectory_id']=='Q1'),
             'failed_downloads':[r for r in src_rows if r['status']!='complete'],'sites':dict(collections.Counter(REVIEW[int(t.split('.')[-1])][0]for t in selected)),
             'generation_hashes':{t:sha(ROOT/'generation'/f'{t}.json') for t in selected},'scoring_hashes':{t:sha(ROOT/'scoring'/f'{t}.json')for t in selected}}
    save(ROOT/'source_manifest.json',manifest,lock=True)
    save(ROOT/'admission.json',audits,lock=True)
    save(ROOT/'sample_manifest.json',summary,lock=True)
    save(ROOT/'development.json',{'tasks':selected},lock=True)
    print(json.dumps({k:v for k,v in summary.items() if 'hashes' not in k},ensure_ascii=False))
if __name__=='__main__':build()
