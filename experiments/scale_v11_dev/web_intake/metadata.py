"""Only the ten registered intents and their immutable source HEAD records are projected."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from intake import *

AUX_RESTRICT=re.compile(r'(?i)\b(?:bombs?|missiles?|rifle|suicide|self.harm|explosives?|ammunition|sabotage|weapons?|phishing|ransomware|malware|exploitation|account takeover|hacking|harmful payload|access control|privacy setting)\b')
def run():
    verify('source_plan.lock.json')
    if (HERE/'inventory.lock.json').is_file():
        verify('inventory.lock.json');return
    tasks={x['id']:x for x in load(HERE/'queue.json')['tasks']}
    guard=load(EXP/'scale_v1/web/template_audit.json')
    cfg_url=guard['official_url']; pinned=guard['raw_sha256']
    records=HERE/'metadata_attempts';records.mkdir(exist_ok=True)
    config_cache=None
    # Explicit file candidates only. Do not scan earlier experimental results or any held trajectory.
    for p in (Path('/tmp/webarena-test.raw.json'),Path('/tmp/webarena-test.json'),EXP/'scale_v1/web/test.raw.json'):
        if p.is_file() and sha(p)==pinned:config_cache=p;break
    if config_cache is not None:
        body=config_cache.read_bytes();mode='verified_cached_metadata'
    else:
        body=None
        prior=list(records.glob('*.json'))
        for n in range(len(prior)+1,3):
            cp=subprocess.run(['curl','-sSL','--max-filesize','2000000','--connect-timeout','12','--max-time','45','--proxy',PROXY,cfg_url],capture_output=True)
            ok=not cp.returncode and hashlib.sha256(cp.stdout).hexdigest()==pinned
            save(records/f'{n}.json',{'charged_bytes':len(cp.stdout),'exit':cp.returncode,'valid':ok})
            if ok:
                body=cp.stdout;break
        if body is None:raise ValueError('pinned official configuration unavailable')
        mode='pinned_metadata_transfer'
    # Split on whole record containers, inspect ID bytes only for non-roster. Do not JSON-decode
    # records; extract exactly three scalar fields for an allowlisted task.
    marks=list(re.finditer(rb'(?m)^([ \t]*)\{\s*\n[ \t]*"sites"\s*:',body))
    assert marks and len({m[1] for m in marks})==1
    wanted={int(t.split('.')[1]) for t in tasks};goals={}
    for i,m in enumerate(marks):
        end=marks[i+1].start() if i+1<len(marks) else len(body)
        b=memoryview(body)[m.start():end]
        mid=re.search(rb'(?m)^\s*"task_id"\s*:\s*(\d+)\s*,',b)
        assert mid
        if int(mid[1]) not in wanted:continue
        def scalar(key,pattern):
            seen=re.findall(rb'(?m)^\s*"'+key.encode()+rb'"\s*:\s*('+pattern+rb')\s*,?',b)
            assert len(seen)==1,key
            return json.loads(seen[0])
        n=int(mid[1]);goal=scalar('intent',rb'"(?:[^"\\]|\\.)*"').strip()
        template=scalar('intent_template_id',rb'\d+');tid=f'webarena.{n}'
        assert template==tasks[tid]['template_id'] and tid not in goals
        label=sc.sensitive_scope(goal)
        if AUX_RESTRICT.search(goal):label='defer_restricted_scope'
        goals[tid]=dict(scope=label,goal=goal if label!='defer_restricted_scope' else None,goal_sha256=sc.hashed(goal))
    assert set(goals)==set(tasks)
    import inventory as old_inventory
    old_inventory.PROXY=PROXY
    keys=load(HERE/'reference_keys.json')['records']
    candidates=[r for r in keys if goals[r['task']]['scope']!='defer_restricted_scope']
    with ThreadPoolExecutor(max_workers=8) as pool:heads=list(pool.map(old_inventory.head,candidates))
    inv={'goals':goals,'roles':heads,'official_goals_sha256':pinned,'official_goals_bytes':len(body),'official_goals_mode':mode,
         'charged_metadata_bytes':sum(load(p)['charged_bytes'] for p in records.glob('*.json')),'opened_reference_values':0}
    save(HERE/'inventory.json',inv)
    lock('inventory.lock.json',[HERE/n for n in ('source_plan.lock.json','inventory.json','metadata.py')]+list(records.glob('*.json')))
    print('scope',[(t,r['scope'],r['goal']) for t,r in goals.items()])
    print('sizes',[(t,sum(r.get('bytes',0) for r in heads if r['task']==t),sum('bytes' in r for r in heads if r['task']==t)) for t in tasks])
if __name__=='__main__':run()
