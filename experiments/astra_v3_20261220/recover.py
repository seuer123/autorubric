"""Resume interrupted transport, never replace a model answer. Keep every attempt on disk."""
from pipeline import *
import quality,repeat,adaptive,batchio
def extend(s,name,prompt,schema):
 root=PRIVATE/'attempts'/s/name
 req=read(root/'request.json')
 assert req==dict(digest=sha(dump([prompt,schema,MODEL])),prompt=prompt,schema=schema,model=MODEL)
 old=sorted(root.glob('??.json'))
 assert old and not (PRIVATE/'responses'/s/(name+'.json')).exists()
 for p in old:
  z=read(p);assert z['status']=='failed' and not z['tools'] and not z['raw'] and not z['usage'],(s,name,p)
  assert any(i in str(z['errors']).lower() for i in ('workspace routing','timeout','timed out','connection','network','stream disconnected','failed to send','connect','tls handshake')),p
 print('continue transport',s,name,'previous failed requests',len(old),flush=True)
 return infer(s,name,prompt,schema,MODEL,tries=len(old)+2)
def single(s,name):
 if s=='quality':t,sc,_=quality.packet(name)
 elif s in REVISE+CALIBRATE+JUDGE+GENERATE:t,sc=plan(s,MODEL)[1][name]
 elif s in ('secondDirect','secondD'):t,sc=repeat.pack(s,name,repeat.blocks()[name])
 elif s.startswith(('fit','adapt')):t,sc=adaptive.prepare(s)[1][name]
 else:raise ValueError(s)
 extend(s,name,t,sc)
if __name__=='__main__':single(*sys.argv[1:])
