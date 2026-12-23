"""Use only the sealed metadata inventory to assign a single benign development witness."""
from pathlib import Path
import gzip, hashlib, json, re

DIR = Path(__file__).resolve().parent
SRC = DIR.parent / 'source_feasibility'
SEAL = 'a070b41ce5e0fe1615911b3c1c4d57e816491b6fff380e899c3284e0e561fe60'
ROLES = {'S1': 'Anthropic', 'S2': 'Google', 'S3': 'Meta', 'Q1': 'OpenAI'}
TITLE = r'^(admin|pm)-(?:arrange-meeting-rooms|schedule-meeting-[0-9]+|make-spreadsheet)$'

def sha(b): return hashlib.sha256(b).hexdigest()
def encoded(x): return (json.dumps(x, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
def store(p,b):
    if p.exists(): assert b==p.read_bytes(),p
    else: p.write_bytes(b)

def run():
    raw = (SRC/'delivery.lock.json').read_bytes();assert sha(raw)==SEAL
    for f,h in json.loads(raw)['files'].items(): assert sha((SRC/f).read_bytes())==h
    cap=json.loads((SRC/'capacity.json').read_bytes()); meta=json.loads(gzip.decompress((SRC/'tree_metadata.json.gz').read_bytes()))
    candidates=sorted(r['source_task_name'] for r in cap['rows'] if r['included_in_office_name_screen'] and re.fullmatch(TITLE,r['source_task_name']))
    tid=candidates[0]; row,=(r for r in cap['rows'] if r['source_task_name']==tid)
    datarev=meta['commits']['experiments']['revision']; envrev=meta['commits']['TheAgentCompany']['revision']
    selected_tree,=(t for t in meta['trees'] if t['repo']=='TheAgentCompany' and t['oid']==row['definition_tree'])
    prompt,=(e for e in selected_tree['children'] if e['path']=='task.md')
    p={'path':f'workspaces/tasks/{tid}/task.md','repository':'TheAgentCompany/TheAgentCompany','revision':envrev,'blob':prompt['sha'],'size':prompt['size']}
    role_paths={}
    for role,model in ROLES.items():
        sub=cap['submissions'][model]['submission']; data=row['models'][model]; prefix=f'evaluation/1.0.0/{sub}/'
        role_paths[role]={'provider':model,'submission':sub,'repository':'TheAgentCompany/experiments','revision':datarev,'path':prefix+f'trajectories/traj_{tid}-image.json.gz','blob':data['trace_blob'],'size':data['trace_bytes'], 'reference_metadata_only':{'path':prefix+f'results/eval_{tid}-image.json','blob':data['separate_evaluation_blob'],'size':data['separate_evaluation_bytes']}}
    out={'stage':'development administrative source witness','prior_lock_sha256':SEAL,'selector':'Lexicographically first of the 54 prior title candidates matching regex exactly. No substitutions.','regex':TITLE,'candidates':candidates,'task':tid,'prompt':p,'roles':role_paths,'reader_allowlist':['prompt','S1.path','S2.path','S3.path'],'sealed_unread':['Q1.path','all reference_metadata_only objects','all individual checkpoint descriptions, task evaluators, task environment fixture contents, other task documents and case bodies'], 'projection':'Read inert JSON.GZ in memory; keep only enumerated schema, native event indices and action/observation kinds, nonidentifying hashes and lengths, closure and prompt/init checks. Do not execute code, click links, supply credentials, or persist raw role histories. Identify capture boundaries separately from task success.'}
    store(DIR/'registration.lock.json',encoded(out));print(tid,sha(encoded(out)),[(k,v['size']) for k,v in role_paths.items()])
if __name__=='__main__':run()
