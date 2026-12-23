import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import lane

HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent));import shared
REG='6f473d5abdcad8271b91f69992c530368638c1230b738b9e642a317ce9e8bda5'
def acquire():
    assert shared.digest(HERE.parent/'registration.lock.json')==REG
    entries=shared.registry()[:3]
    assert [r['task'] for r in entries]==list(lane.ASSIGN)
    temp=Path(tempfile.mkdtemp(prefix='wildclaw-v58-a-'));print(temp,flush=True)
    def work(row):
        t=row['task'];s=row['roles']['Q1'];f=shared.fetch(t,s)
        packet=shared.projected_role(f,'query');relative=f'packets/{t}.json'
        shared.seal(HERE/relative,packet)
        prompt,sha,blob=lane.get_prompt(t)
        shared.seal(temp/t,{'source':f,'published_prompt':prompt})
        users=[e for e in f['events'] if e['role']=='user'];assert len(users)>=1
        norm=shared.user_binding(f['events'])
        return dict(task=t,slot='Q1',source_git_blob=f['git_blob'],source_sha256=f['source_sha256'],source_bytes=f['source_bytes'],
                    **norm,packet=relative,packet_sha256=shared.digest(HERE/relative),packet_bytes=shared.wire_bytes(packet),public_events=len(f['events']),
                    definition_git_blob=blob,definition_sha256=sha,opening_binding=lane.prompt_binding(users[0]['text'],prompt))
    with ThreadPoolExecutor(3) as pool:rows=list(pool.map(work,entries))
    man={'registration_sha256':REG,'rows':rows,'source_role':'Q1 only','score_headers_parsed':0}
    shared.seal(HERE/'materials.json',man)
    files=['materials.json','lane.py','acquire.py']+[r['packet'] for r in rows]
    shared.seal(HERE/'material.lock.json',{'registration_sha256':REG,'files':{p:shared.digest(HERE/p) for p in files}})
    print('material lock',shared.digest(HERE/'material.lock.json'))
if __name__=='__main__':acquire()
