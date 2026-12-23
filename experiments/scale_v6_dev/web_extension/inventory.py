"""Obtain only verified task intents and source object metadata, before accessing archived trajectories."""
from obtain import *
PROXY=os.environ.get('WEB_ARCHIVE_PROXY','http://127.0.0.1:1082')
def curl(url,args):
    return subprocess.run(['curl','--silent','--show-error','--proxy',PROXY,'--connect-timeout','7','--max-time','30',*args,url],capture_output=True)
def head(r):
    url=sc.url(r)
    for _ in range(2):
        res=curl(url,['--head'])
        kv={k.strip().lower():v.strip()for line in res.stdout.decode(errors='replace').splitlines() if ':' in line for k,v in [line.split(':',1)]}
        if res.returncode==0 and kv.get('x-repo-commit')==sc.REV and kv.get('x-linked-size','').isdigit() and len(kv.get('x-linked-etag','').strip('"')) in (40,64):
            return {**r,'bytes':int(kv['x-linked-size']),'blob':kv['x-linked-etag'].strip('"'),'revision':sc.REV}
    return {**r,'missing':'no_verified_object_metadata'}
def main():
    verify('source_plan.lock.json');t=load(V1/'web/template_audit.json');q={r['id']:r for r in load(HERE/'queue.json')['tasks']}
    cp=curl(t['official_url'],['--location','--fail','--max-filesize','2000000'])
    need(cp.returncode==0 and hashlib.sha256(cp.stdout).hexdigest()==t['raw_sha256'],'pinned WebArena task configuration')
    allow={int(a.split('.')[1]) for a in q}
    filt='select(.task_id as $t | $id | index($t))|{task_id,intent,intent_template_id}'
    p=subprocess.run(['jq','-c','--argjson','id',json.dumps(sorted(allow)),'.[]|'+filt],input=cp.stdout,capture_output=True)
    need(p.returncode==0,'goal whitelist')
    goals={}
    for s in p.stdout.splitlines():
        x=json.loads(s);tid='webarena.'+str(x['task_id']);assert x['intent_template_id']==q[tid]['template_id']
        intent=x['intent'].strip();status=sc.sensitive_scope(intent)
        goals[tid]={'goal':intent if status!='defer_restricted_scope' else None,'scope':status,'goal_sha256':sc.hashed(intent)}
    assert set(goals)==set(q)
    keys=load(HERE/'reference_keys.json')['records']
    with ThreadPoolExecutor(max_workers=8)as ex:heads=list(ex.map(head,[r for r in keys if r['archive_key_count']==1 and r['expert_key_rows']>=1 and goals[r['task']]['scope']!='defer_restricted_scope']))
    out={'goals':goals,'official_goals_bytes':len(cp.stdout),'official_goals_sha256':t['raw_sha256'],'roles':heads,'expert_label_values_read':0,'raw_local_cache':'No named original role JSON found in prior formal visible/ or the work cache for any new ID. For downloads accept a matching HuggingFace blob-cache object if present.'}
    save(HERE/'inventory.json',out);print([(k,v['scope'],v['goal'])for k,v in goals.items()]);print('objects',len(heads),'verified size',sum(r.get('bytes',0) for r in heads),'pending',sum('bytes'not in r for r in heads))
if __name__=='__main__':main()
