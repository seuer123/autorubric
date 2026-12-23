from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import reader as r
from acquire import H,safe

def norm(text):
    return '\n'.join(l.strip() for l in text.replace('\r','').splitlines() if l.strip())
def one(b):
    t,v=b; allowed=v['allowed']; prompt,p=r.one('prompt',allowed['prompt'],t);events,q=r.one('Q1',allowed['Q1'],t)
    old=r.read_json(r.HERE/'views'/(t+'.json'))['sources']; assert (old['Q1']['source_sha256'],old['prompt']['source_sha256'])==(q['source_sha256'],p['source_sha256'])
    cases=[]; u=norm(prompt).splitlines()
    for e in events:
        if 'observation' not in e:continue
        s=e.get('content','');pos=[];beg=0;lines=s.replace('\r','').splitlines()
        for l in u:
            for i in range(beg,len(lines)):
                got=lines[i].strip()
                if re.sub(r'^\d+\s*\t','',got)==l or got==l:
                    pos.append(i);beg=i+1;break
            else:break
        if len(pos)==len(u):cases.append({'event':e['id'],'cause':e['cause'],'ordered_source_line_indexes':pos,'sha256':r.digest('\n'.join(re.sub(r'^\d+\s*\t','',lines[i].strip()) for i in pos).encode())})
    public=[]
    for e in events:
        if e.get('action')=='finish':
            # Schema inspect only. Never read thought/final_thought, only a documented separate public field if available.
            a=e.get('args',{});m=e.get('message',None)
            public.append({'event':e['id'],'native_top_keys':sorted(e),'native_arg_keys':sorted(a),'outputs_keys':list(a.get('outputs') or {}),'outer_message_present':isinstance(m,str),'outer_message':safe(m) if isinstance(m,str) and m.strip() in ('Agent finished.','Agent finished','Task completed.','Task completed') else None,'outer_message_unprojected':isinstance(m,str) and m.strip() not in ('Agent finished.','Agent finished','Task completed.','Task completed')})
    return t,{'norm_sha256':r.digest(norm(prompt).encode()),'anchors':cases,'terminal':public}
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=4) as p:out=dict(p.map(one,r.release(H).items()))
 r.emit(r.HERE/'prompt_and_terminal.json',out)
 for k,v in out.items():print(k,[(x['event'],x['sha256']==v['norm_sha256']) for x in v['anchors']],v['terminal'])
