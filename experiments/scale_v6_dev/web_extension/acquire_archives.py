"""Receipt-pinned inert public archive projection; discard raw media and nonvisible fields."""
from obtain import *
from inventory import PROXY
from time import time
from threading import Lock
M=Lock()
PREVIOUS_META_READS=2
# Both indexes fetched the identical pinned config; first projection failed locally with a jq syntax error.
def charged(inv):
    return inv['official_goals_bytes']*PREVIOUS_META_READS+sum(load(p)['charged_bytes']for p in (HERE/'transfer_attempts').glob('*.json'))
def destp(r):
    return HERE/'visible'/r['task']/(r['role']+'.json'),HERE/'source_receipts'/(r['task']+'_'+r['role']+'.json')
def get_bytes(r,temp,inv):
    size=r['bytes'];cache=Path.home()/'.cache/huggingface/hub/datasets--McGill-NLP--agent-reward-bench/blobs'/r['blob']
    if cache.is_file() and cache.stat().st_size==size:
        raw=cache.read_bytes()
        if r['blob'] in (hashlib.sha256(raw).hexdigest(),hashlib.sha1(f'blob {size}\0'.encode()+raw).hexdigest()):
            temp.write_bytes(raw);return 'verified_local_blob',0
    prior=list((HERE/'transfer_attempts').glob(r['task']+'_'+r['role']+'_*.json'))
    for n in range(len(prior)+1,3):
        f=HERE/'transfer_attempts'/(r['task']+'_'+r['role']+'_'+str(n)+'.json')
        with M:
            if charged(inv)+size>CAP:raise ValueError('remaining cumulative cap')
            save(f,dict(task=r['task'],role=r['role'],charged_bytes=size,status='reserved'))
        u=sc.url(r)
        cp=subprocess.run(['curl','--silent','--show-error','--fail','--location','--connect-timeout','12','--max-time','140','--max-filesize',str(size),'--proxy',PROXY,'--output',str(temp),u],capture_output=True)
        recv=temp.stat().st_size
        raw=temp.read_bytes()
        ok=cp.returncode==0 and recv==size and r['blob'] in (hashlib.sha256(raw).hexdigest(),hashlib.sha1(f'blob {size}\0'.encode()+raw).hexdigest())
        with M:save(f,dict(task=r['task'],role=r['role'],charged_bytes=recv,status='complete' if ok else 'failed',curl_exit=cp.returncode),immutable=False)
        if ok:return 'pinned_remote',recv
        temp.write_bytes(b'')
    raise ValueError('exhausted_verified_get')
def fetch(r,inv):
    dest,receipt=destp(r)
    if dest.is_file() and receipt.is_file():
        m=load(receipt);assert sha(dest)==m['visible_sha256'] and m['blob']==r['blob'];return True
    (HERE/'_acquisition').mkdir(exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=HERE/'_acquisition')as tmp:
            p=Path(tmp)/'blob';p.touch();origin,recv=get_bytes(r,p,inv)
            rawsha=sha(p)
            proc=subprocess.Popen(['jq','-c','--stream',sc.JQ,str(p)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            md={};steps={}
            for ln in proc.stdout:
                path,value=json.loads(ln)
                if len(path)==1:md[path[0]]=value;continue
                s=steps.setdefault(path[1],{})
                if len(path)==4:
                    tabs=s.setdefault('open_pages_urls',[]);assert len(tabs)==path[3];tabs.append(value)
                else:s[path[2]]=value
            assert proc.wait()==0 and md['agent']==r['model'] and sorted(steps)==list(range(len(steps)))
            seq=[{k:s.get(k)for k in ('num','action','url','axtree','open_pages_urls','last_action_error')}for i,s in sorted(steps.items())]
            assert seq and seq[-1]['action'] is None and all(s['num']==i and s['axtree'] and s['open_pages_urls'] and (s['action'] or i==len(seq)-1)for i,s in enumerate(seq))
            assert md['goal'].strip()==inv['goals'][r['task']]['goal'].strip()
            v={'goal':md['goal'],'seed':md['seed'],'steps':seq};save(dest,v)
            save(receipt,{**r,'raw_sha256':rawsha,'visible_sha256':sha(dest),'acquired_bytes':recv,'source_mode':origin})
        return True
    except (OSError,ValueError,KeyError,TypeError,AssertionError)as ex:
        save(HERE/'acquisition_failures'/(r['task']+'_'+r['role']+'.json'),dict(reason=type(ex).__name__,stage='archive or fixed allowlist projection',detail=(str(ex)[:70] if isinstance(ex,ValueError) else None)));return False
def main():
    verify('source_plan.lock.json');inv=load(HERE/'inventory.json')
    seal('inventory.lock.json',[HERE/x for x in ('source_plan.lock.json','inventory.json','inventory.py','acquire_archives.py')])
    logs=[];budget_stop=False
    for t in load(HERE/'queue.json')['tasks']:
        tid=t['id'];items=[r for r in inv['roles']if r['task']==tid]
        if inv['goals'][tid]['scope']=='defer_restricted_scope':status='excluded_nonordinary_goal_before_trajectory'
        elif len(items)!=4 or any(r.get('missing') or r['expert_key_rows']!=1 for r in items):status='no_complete_archive_or_external_key'
        elif budget_stop:status='unattempted_after_cumulative_cap'
        elif sum(r['bytes']for r in items if not destp(r)[1].exists())+charged(inv)>CAP:status='quartet_exceeds_remaining_budget';budget_stop=True
        else:
            with ThreadPoolExecutor(max_workers=4)as pool:done=list(pool.map(lambda r:fetch(r,inv),items))
            status='complete' if all(done)else 'incomplete_source_or_projection'
        logs.append({'task':tid,'rank':t['rank'],'status':status})
        print(tid,status,charged(inv),flush=True)
    save(HERE/'acquisition.json',{'rows':logs,'metadata_get_attempts':PREVIOUS_META_READS,'metadata_bytes':inv['official_goals_bytes']*PREVIOUS_META_READS,'archive_and_metadata_charged_bytes':charged(inv),'cap':CAP,'score_values_read':0})
if __name__=='__main__':main()
