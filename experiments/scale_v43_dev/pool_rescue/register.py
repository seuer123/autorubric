"""Prespecify exactly two trace blobs and one already-exposed public prompt, using only metadata."""
from pathlib import Path
import gzip,hashlib,json,sys
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;CAP=BASE/'pool_capacity'
sys.path.insert(0,str(CAP));import audit
TASK='pm-create-plane-issue';MODELS={'S4':'nova-pro-v1:0','S5':'qwen2.5-72b'}
CAPSEAL='a5881613b5d05162ceb2fd37cee3a2c50f2aee87fdb2b09aa65fdb85ec26e9be';OLDSEAL='70ff6ae5c78b8bd71bfa6ed8bb491725290d9c4adaa2ca3a526496acb001bb0e'

def run():
    blob=(CAP/'delivery.lock.json').read_bytes();assert audit.h(blob)==CAPSEAL
    cs=json.loads(blob)['files'];meta=(CAP/'git_tree_metadata.json.gz').read_bytes();assert audit.h(meta)==cs['git_tree_metadata.json.gz'];pack=json.loads(gzip.decompress(meta))
    _,tasks,_,release,names=audit.inputs();assert TASK in tasks
    old=(BASE/'support'/'delivery.lock.json').read_bytes();assert audit.h(old)==OLDSEAL
    oldfiles=json.loads(old)['files'];oldcase='cases/'+TASK+'.json'
    lockraw=(BASE/'registration.lock.json').read_bytes();assert audit.h(lockraw)==audit.REG
    m=(BASE/'manifest.json').read_bytes();assert audit.h(m)==json.loads(lockraw)['files']['manifest.json'];t,=(v for v in json.loads(m)['tasks'] if v['task']==TASK)
    roles={}
    for role,model in MODELS.items():
        def table(oid):
            tab=[{**x,'path':names[x['name_digest']]} for x in pack['trees'][oid]];assert audit.treehash(tab)==oid;return tab
        top=table(release[model]);tr=audit.child(top,'trajectories');file='traj_'+TASK+'-image.json.gz';e,=(n for n in table(tr) if n['path']==file and n['type']=='blob' and n['size']>0)
        roles[role]={'provider':audit.FAMILIES[model],'model':model,'repository':audit.ORG+'/'+audit.EXP,'revision':audit.REV,'path':'evaluation/1.0.0/'+audit.PREF+model+'/trajectories/'+file,'size':e['size'],'blob':e['sha'],'trace_tree':tr}
    assert len({r['blob'] for r in [*t['roles'].values(),*roles.values()]})==6 and len({r['provider'] for r in [*t['roles'].values(),*roles.values()]})==6
    x={'stage':'retrospective development pool repair of already-exposed target; main roster unchanged', 'task':TASK,'allow_acquire':['prompt','S4','S5'],'deny_new_fetch':['Q1','S1','S2','S3','any other task','any evaluator or result or checkpoint'],'prior_v43_registration_sha256':audit.REG,'ten_model_capacity_delivery_sha256':CAPSEAL,'old_support_delivery_sha256':OLDSEAL,'old_support_case_sha256':oldfiles[oldcase],'baseline_held_query_provider':t['roles']['Q1']['provider'],'prompt':t['prompt'],'roles':roles,'comparison':'Compare exact normalized visible fingerprint; post-prompt shape is ordered native action/observation kinds plus same old operation vocabulary for actions. Additional comparison of raw ordered action_kinds. For old vs new pairs lacking retained shingle sets, do not approximate old-new shingle overlap. An extended three-S subset is supported structurally when every member read all task lines, finished, has a positive post-prompt segment count and one nonempty response per tool action and all three action sequences differ; report stricter all-receipt binding as sensitivity. Enumerate all eligible subsets and choose first lexicographically if requested; keep original Q/Q label and main counts separate. No claim of independence of underlying strategies or utility.'}
    audit.store(HERE/'registration.lock.json',audit.encode(x));print(TASK,audit.h(audit.encode(x)),[(k,v['size']) for k,v in roles.items()])
if __name__=='__main__':run()
