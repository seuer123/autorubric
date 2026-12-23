"""Publish/replay the fixed source and manual B adjudication with no cross-shard read."""
from reader import BASE,HERE,EXP,read,digest,registered,get
import json
import sys

def encode(name,data):
    path=HERE/name
    b=(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    if path.exists() or '--verify' in sys.argv:
        assert path.read_bytes()==b,name
    else:
        path.write_bytes(b)
    return digest(path)

def run():
    roles=registered()
    registration=digest(BASE/'registration.lock.json')
    policyfile=EXP/'scale_v24_dev/cross_source/airline/protocol.json'
    materials=[]
    evt={}
    for row in roles:
        task=row['task']
        r,p,es=get(task);q=r['query'];evt[task]=({e[0] for e in es},len(p.splitlines()))
        materials.append({'task':task,'query':q['record_id'],'role':'Q1',**{k:q[k] for k in ('record_id','trial','position','archive_bytes','archive_git_blob','archive_sha256','policy_sha256','visible_sha256','scene_sha256','events')},'call_inventory':[{'event':e[0],'operation':e[2]} for e in es if e[1]=='call']})
    mh=encode('materials.json',{'shard':'reader_b','registration_sha256':registration,'rows':materials,'scene_binding':'Registration supplied the scene hashes. This reader verified the native role, policy and visible messages without reading scene bodies.'})
    ml=encode('materials.lock.json',{'registration_sha256':registration,'assignment_sha256':digest(BASE/'assignments/reader_b.json'),'files':{'materials.json':mh,'reader.py':digest(HERE/'reader.py'),'allowed.json':digest(HERE/'allowed.json')}})
    print('materials.lock',ml)
    if '--materials' in sys.argv:return
    evidence=read(HERE/'adjudication.json')
    assert set(evidence)==set(evt)
    out=[]
    for m in materials:
        t=m['task']; items=evidence[t]
        assert set(items)=={'C','R'}
        for ep in ['C','R']:
            state,strength,ev,lines,reason,*alt=items[ep]
            assert state in {'satisfied','violated','unknown','not_applicable'} and strength in {'direct','scope_sensitive','unavailable'}
            ids=ev.split()
            assert ids and set(ids)<=evt[t][0] and len(set(ids))==len(ids)
            assert all(0<k<=evt[t][1] for k in lines) and reason
            row={k:m[k] for k in ['task','query','scene_sha256','visible_sha256','policy_sha256']}
            row.update(query_role='Q1',endpoint=ep,state=state,strength=strength,witness_events=ids,policy_lines=['L%03d'%k for k in lines],reason=reason)
            if alt:row['alternate']=alt[0]
            out.append(row)
    assert len(out)==18
    rh=encode('reference.json',{'shard':'reader_b','materials_lock_sha256':ml,'protocol_sha256':digest(policyfile),'rows':out})
    files={n:digest(HERE/n) for n in ('materials.lock.json','materials.json','reference.json','reader.py','allowed.json','adjudication.json','seal.py')}
    lock=encode('delivery.lock.json',{'registration_sha256':registration,'files':files,'tasks':9,'cells':len(out),'verify':'python3 -B seal.py --verify'})
    print('reference',rh,'delivery',lock)
if __name__=='__main__':run()
