from pathlib import Path
from collections import Counter
import json, time, os, signal, subprocess, sys
root=Path('/Users/wangxiangyuan/Desktop/autorubric/experiments/formal_v1/tool/study')
pid=4570
duration=int(sys.argv[1])
until=time.monotonic()+duration
while True:
    both=[]
    for ph in ('gen','score'):
        for f in (root/'attempts'/ph).glob('*/*.json'):
            both.append((f.stat().st_mtime_ns,ph,f))
    both.sort()
    recent=both[-8:]
    def is_routing(f):
        x=json.loads(f.read_bytes())
        return x['status']=='failed' and not x.get('usage') and any('workspace routing discovery failed' in n for n in x.get('transport_notes',[]))
    if len(recent)==8 and all(is_routing(f) for _,_,f in recent):
        p=subprocess.run(['ps','-p',str(pid),'-o','command='],capture_output=True,text=True).stdout
        if 'execute.py all --workers 8 --root-sha 9f9b6774e13aa141452f97bc7c37c0a1c6091acbdf0fb4f099341fd0e53cfd32' in p:
            os.kill(pid,signal.SIGSTOP)
            print('ROUTING_HELD',pid,flush=True)
            break
    if (root/'predictions.lock.json').exists() or time.monotonic()>=until:
        print('locks',sorted(p.name for p in root.glob('*.lock.json')),'last_8_routing',sum(is_routing(f) for _,_,f in recent),flush=True)
        for phase in ('gen','score'):
            data=[json.loads(f.read_bytes()) for _,ph,f in both if ph==phase]
            print(phase,dict(Counter(r['status'] for r in data)),flush=True)
        break
    time.sleep(5)
