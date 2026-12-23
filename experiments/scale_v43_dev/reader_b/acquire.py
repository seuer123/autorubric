"""Isolate only allowed public speech, ordinary task operations and native observations. Never execute a trace."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re,json
import reader as r
H='cb1b0bb6c1a8eb61e2ea8b44e459aa1ceacf78ebafc80c0a536efd01db94a3b4'
def safe(text):
    text=re.sub(r'(?i)(https?://[^\s?]+)\?[^\s]+',r'\1?[parameters omitted]',text)
    text=re.sub(r'(?i)((?:password|token|api[_ -]?key|authorization|secret)\s*[=:]\s*)[^\s,;&}]+',r'\1[withheld]',text)
    text=re.sub(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}', '[mailbox]',text)
    text=re.sub(r'(?i)\b[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}\b',lambda m:'object-'+r.digest(m[0].encode())[:10],text)
    return text
def produce(item):
    t,v=item;allowed=v['allowed'];out={};src={}
    for role in ('prompt','Q1'):
        out[role],src[role]=r.one(role,allowed[role],t)
    ev=out['Q1'];case=out['prompt'];proof=r.bind(ev)
    safe_events=[]
    for e in ev:
        addr=e['id']
        if 'observation' in e:
            x={'id':addr,'role':'observation','kind':e['observation'],'cause':e['cause'],'content':safe(e.get('content',''))}
            extras=e.get('extras',{})
            x['flags']={k:extras[k] for k in ['error','exit_code','is_error'] if k in extras}
        else:
            args=e.get('args',{});op=e['action']
            x={'id':addr,'role':e['source'],'kind':op}
            keys=('content',) if op=='message' else ('final_thought','outputs') if op=='finish' else ('command','browser_actions','code')
            for k in keys:
                if k=='final_thought':continue
                if k not in args:continue
                v=args[k]
                if isinstance(v,dict):
                    # OpenHands finish may expose only auxiliary, unstructured state.
                    x['public_output_shape']=list(v)
                elif isinstance(v,str):
                    x[k]=safe(v)
        safe_events.append(x)
    dir=r.HERE/'views';dir.mkdir(exist_ok=True)
    r.emit(dir/(t+'.json'),{'task':t,'query':'Q1','objective':safe(case),'view':safe_events,'structural':proof,'sources':src})
    return t,len(ev),len(case)
if __name__=='__main__':
    b=r.read_json(r.HERE/'input.lock.json');assert r.release(H)==b['assignments']; assert all(r.digest((r.HERE/f).read_bytes())==h for f,h in b['files'].items())
    with ThreadPoolExecutor(max_workers=4) as p:
        for result in p.map(produce,b['assignments'].items()):print(*result)
