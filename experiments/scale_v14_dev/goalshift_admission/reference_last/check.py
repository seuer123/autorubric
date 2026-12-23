import sys,json,hashlib
from pathlib import Path
H=Path(__file__).resolve().parent
P=H.parent
sys.path.insert(0,str(P));sys.path.insert(0,str(P.parents[1]/'scale_v2_dev/source_expansion'))
from project_json import Document
from catalog import visible,digest
CACHE=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v14-goalshift-public')
def h(b):return hashlib.sha256(b).hexdigest()
def load(): 
    q=(P/'shortlist.json').read_bytes();assert h(q)=='84b99b1f91c2c3ca25a34d27a2c58173b532edc1821b8309ee280de002023910'
    candidates=json.loads(q)['tasks'][3:];assert [c['task'] for c in candidates]==['26_systematic','61_systematic','44_systematic']
    man=json.loads((P/'source_manifest.json').read_bytes());src={v['path']:v for v in man['files']}
    f=candidates[0]['model_heldout_query']['file'];assert all(c['model_heldout_query']['file']==f for c in candidates)
    raw=(CACHE/f).read_bytes();assert h(raw)==src[f]['sha256'];d=Document(raw);root=d.fields()
    info=d.fields(root['info'][0]);env=d.fields(info['environment_info'][0]);pol=d.scalar(env['policy'])
    lookup={c['model_heldout_query']['position']:c for c in candidates};out=[]
    for i,s in enumerate(d.array(root['simulations'])):
        if i not in lookup:continue
        c=lookup[i];r=c['model_heldout_query'];row=d.fields(s[0]);assert d.scalar(row['id'])==r['record_id'] and d.scalar(row['task_id'])==c['task'] and d.scalar(row['trial'])==r['trial']
        ev=[];thinks=set()
        for z in d.array(row['messages']):
            fields=d.fields(z[0]);role=d.scalar(fields['role']);ident=d.scalar(fields['id']) if 'id' in fields else None
            item={'role':role,'id':ident}
            if role=='tool' and ident in thinks: item['content']=''
            else: item.update({k:d.scalar(fields[k]) for k in ['content','display_content','error'] if k in fields})
            if 'tool_calls' in fields and raw[fields['tool_calls'][0]]==91:
                item['tool_calls']=[]
                for a in d.array(fields['tool_calls']):
                    g=d.fields(a[0]);name=d.scalar(g['name']);ident=d.scalar(g['id'])
                    if name=='think':args={};thinks.add(ident)
                    else:x,y=g['arguments'];args=json.loads(raw[x:y])
                    item['tool_calls'].append({'id':ident,'name':name,'arguments':args})
            ev.append(item)
        events,errors=visible(ev);assert not errors and digest(events)==r['visible_sha256'] and digest(pol)==r['policy_sha256']
        out.append((c['task'],r,pol,events,src[f]))
    return out
if __name__=='__main__':
 for t,r,p,ev,_ in load():
    if sys.argv[1]=='policy':print('\n'.join(f'{j} {v}' for j,v in enumerate(p.splitlines(),1) if v));break
    if sys.argv[1]!=t.split('_')[0]:continue
    for i,v in enumerate(ev,1):
     print(i,*[str(x)[:320] for x in v])
