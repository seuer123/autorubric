"""Verify a pinned release with directory metadata only. Never GET an episode or task body."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
TRACE = 'f2cafb4e53d0f5ae8edd2097c3b60276ecf2d04f'
FIXTURE = '9de43d88f7ccba3a246d61b38f05a5a4e4d95ccf'
CODE = '3d22dcf20b2cba1b56f2784cc0265ef566ef6402'
MAIN = 'https://huggingface.co/api/datasets/internlm/'
SOURCES = {
    'traces': MAIN + 'WildClawBench-Trajectories/revision/' + TRACE + '?blobs=true',
    'fixtures': MAIN + 'WildClawBench/revision/' + FIXTURE + '?blobs=true',
    'definitions': 'https://api.github.com/repos/InternLM/WildClawBench/git/trees/' + CODE + '?recursive=1',
}
OFFICE = ['01_Productivity_Flow_task_6_calendar_scheduling',
          '03_Social_Interaction_task_1_meeting_negotiation',
          '03_Social_Interaction_task_2_chat_action_extraction',
          '03_Social_Interaction_task_3_chat_multi_step_reasoning',
          '03_Social_Interaction_task_4_chat_thread_consolidation',
          '03_Social_Interaction_task_5_chat_escalation_routing',
          '03_Social_Interaction_task_6_chat_cross_dept_update_zh']
APPLIED = ['01_Productivity_Flow_task_3_bibtex','01_Productivity_Flow_task_10_pdf_digest']
PILOT = [OFFICE[0], OFFICE[4], *APPLIED]
# No performance or capture-status information is used in assigning roles.
ROLES = {'S1':('openclaw-claude-opus-4.8-thinking','Anthropic'),
         'S2':('openclaw-grok-4.5','xAI'),
         'S3':('openclaw-qwen3.8-max','Alibaba'),
         'S4':('openclaw-kimi-k3','Moonshot'),
         'Q1':('openclaw-gpt-5.6-sol','OpenAI')}

def fetch(item):
    key,url = item
    with urlopen(Request(url,headers={'User-Agent':'metadata-only-source-audit'}),timeout=35) as resp:
        return key,json.load(resp)

def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()

def sha(blob):
    return hashlib.sha256(blob).hexdigest()

def ref(obj):
    return {key:obj[key] for key in ('rfilename','blobId','size')}

def build():
    with ThreadPoolExecutor(3) as pool:
        src=dict(pool.map(fetch,SOURCES.items()))
    assert src['traces']['sha']==TRACE and src['fixtures']['sha']==FIXTURE
    assert not src['definitions']['truncated']
    # Limit stdout and stored identities to the office/applied title allowlist.
    release = collections.defaultdict(dict)
    for x in src['traces']['siblings']:
        p=x['rfilename'].split('/')
        if len(p)!=3 or p[0]!='traces' or not p[2].endswith('.jsonl'): continue
        task=p[2][:-6]
        assert p[1] not in release[task] and x['size']>0
        release[task][p[1]]=ref(x)
    models=sorted(set.union(*(set(z) for z in release.values())))
    def distinct(r): return len({v['blobId'] for v in r.values()})
    fixtures=src['fixtures']['siblings']
    definitions={x['path']:x for x in src['definitions']['tree'] if x['type']=='blob'}
    rows=[]
    for key in OFFICE+APPLIED:
        stem,title=key.split('_task_',1)
        base='workspace/'+stem+'/task_'+title+'/'
        exec_files=[ref(x) for x in fixtures if x['rfilename'].startswith(base+'exec/') and not x['rfilename'].split('/')[-1].startswith('.') and x['size']>0]
        gt_files=[ref(x) for x in fixtures if x['rfilename'].startswith(base+'gt/') and not x['rfilename'].split('/')[-1].startswith('.') and x['size']>0]
        task_path='tasks/'+stem+'/'+key+'.md'
        doc=definitions[task_path]
        roles={s:{'provider':p,'model':m,**release[key][m]} for s,(m,p) in ROLES.items()}
        rows.append({'task_id':key,'public_definition':{'path':task_path,'blob':doc['sha'],'bytes':doc['size']},'included_in_proposed_four':key in PILOT,
                     'init_files':exec_files,'separate_expected_artifacts':gt_files,
                     'all_model_runs':release[key], 'proposed_roles':roles})
    all_sig=[(sha(key.encode()),sorted((m,v['blobId'],v['size']) for m,v in rr.items())) for key,rr in release.items()]
    image=next(x for x in fixtures if x['rfilename']=='Images/wildclawbench-ubuntu_v1.3.tar')
    return {'sources':SOURCES,'licenses':{k:src[k].get('cardData',{}).get('license') for k in ['traces','fixtures']},'gated':{k:src[k].get('gated') for k in ['traces','fixtures']},
            'trace_dataset_card_git':ref(next(x for x in src['traces']['siblings'] if x['rfilename']=='README.md')),
            'fixture_dataset_card_git':ref(next(x for x in fixtures if x['rfilename']=='README.md')),
            'openclaw_image':{**ref(image),'lfs':image.get('lfs')},
            'total_tasks':len(release),'trace_files':sum(map(len,release.values())),
            'exact_model_count_histogram':dict(sorted(collections.Counter(map(len,release.values())).items())),
            'distinct_git_blob_count_histogram':dict(sorted(collections.Counter(map(distinct,release.values())).items())),
            'all_models':models, 'complete_task_x_model_keys':all(sorted(r)==models for r in release.values()),
            'all_task_identity_model_blob_size_digest':sha(canonical(sorted(all_sig))),
            'office_title_ids':len(OFFICE),'office_ids_with_nonempty_separate_artifact':sum(bool(row['separate_expected_artifacts']) for row in rows[:len(OFFICE)]),
            'candidate_rows':rows,'proposed_four':PILOT, 'bodies_opened':0, 'directly_adjudicable_endpoints_established':0}
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--refresh',action='store_true',help='verify the published immutable directory metadata against the local index')
    ap.add_argument('--write',action='store_true',help='initialize an absent index')
    cmd=ap.parse_args()
    if cmd.write or cmd.refresh:
        result=build()
        dest=HERE/'index.json'
        if cmd.write:
            with dest.open('x') as f: f.write(json.dumps(result,indent=2,sort_keys=True,ensure_ascii=False)+'\n')
        else: assert canonical(result)==canonical(json.loads(dest.read_bytes()))
    else:
        lock=json.loads((HERE/'delivery.lock.json').read_bytes())
        for name,expected in lock['files'].items(): assert sha((HERE/name).read_bytes())==expected
        result=json.loads((HERE/'index.json').read_bytes())
    rows=result['candidate_rows']
    assert all(len(set(v['provider'] for v in z['proposed_roles'].values()))==5 for z in rows)
    print('verified: %d task keys, %d archive objects, %d office-title candidates, %d of them with separate nonempty expected files, %d proposed metadata pilot, no witnessed endpoints'%(
       result['total_tasks'],result['trace_files'],result['office_title_ids'],result['office_ids_with_nonempty_separate_artifact'],len(result['proposed_four'])))
if __name__=='__main__': main()
