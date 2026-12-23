"""Build one offline, read-only HTML for review. Keep original trajectories local."""
from batchio import load,output,ROOT,PRIVATE,BINS
from materials import rows
from pipeline import BATCH_OF
import sys,re,json,html
from pathlib import Path
from functools import lru_cache
from inference import sha
@lru_cache(None)
def get(s,b):return output(s,b)
def clean(t):
 # Redact directly identifying formats from illustrative model text. Never export raw recordings.
 t=re.sub(r'\b[\w+.-]+@[\w.-]+\.[a-zA-Z]{2,}\b','[email]',t)
 t=re.sub(r'(?<!\w)(?:\+?\d[\s().-]*){10,16}(?!\w)','[number]',t)
 t=re.sub(r'(?<![\w.])#?\d{7,}(?![\w.])','[id]',t)
 return t
def build(full=True,follow=False):
 if full:
  from inference import read
  lock=read(ROOT/'predictions.lock.json')
  for f,d in lock.items():assert sha((PRIVATE/f if f in ('gate.json','final_rules.json') else ROOT/f).read_bytes())==d
 def index(n):return {r['key']:r for r in rows(ROOT/n)}
 signals=index('signals.csv');sel={n:index(f'selection{n}.csv') for n in range(2,6)}
 ad=index('adaptive_selection.csv');proofs=index('certificates.csv')
 if full:
  actual=index('references.csv');pred=index('predictions.csv');gates=load('gate');audit=index('case_evidence.csv')
 if follow:
  assert full
  fx=read(ROOT/'follow_predictions.lock.json')
  for f,hash0 in fx.items():assert sha((ROOT/f).read_bytes())==hash0
  fp=index('follow_predictions.csv');fr=index('follow_rules.csv')
  @lru_cache(None)
  def fres(s,b):return read(PRIVATE/'post'/'responses'/s/(b+'.json'))['data']
 nms={'tau':'客服','web':'网页','coding':'代码'}
 cards=[]
 for k,z in signals.items():
  item=sel[5][k];b=BATCH_OF[k];name=item['task'];dom=item['domain']
  d=dict(id=name,area=nms[dom],matrix=z['votes'].split('|'),results=z['outcomes'],n=int(ad[k]['n']),chars=list(map(int,z['lengths'].split('|'))))
  proof=proofs[k];assert proof['certified']=='1' and int(proof['minimum'])==d['n']
  d['proof']=dict(cap=int(proof['cap']),total=int(proof['total']),terms=[[t.split(':')[0],int(t.split(':')[1])] for t in proof['features'].split('|') if t],load=proof['load'])
  d['defs']=[clean(a['definition']) for a in get('map',b)[k]['criteria']]
  d['sets']={f'{tag}{n}':sel[n][k][tag+'_set'][1:] for n in range(2,6) for tag in ('RCDMS' if n==5 else 'RCD')}
  d['summary']={arm:[clean(t) for t in get(stage,b)[k]['checks']] for arm,stage in [('D','genD'),('D2','pairD'),('C','genC'),('R','genR')]}
  if full:
   for arm,stage in [('T','genT'),('M','genM'),('S','genS'),('Dx','revD'),('U','revU'),('Da','fitD'),('R2','pairR'),('C2','pairC')]:
    d['summary'][arm]=[clean(t) for t in get(stage,b)[k]['checks']]
   g=gates[k]['D']
   d['gate']={p:g[p] for p in ('orig','rev','reason','accept','held','verdicts0','verdicts1','known')}
   d['ref']=int(actual[k]['target']);d['pred']={a:int(v) for a,v in pred[k].items() if a!='key'}
   d['evidence']={a:clean(get(s,b)[k]['evidence']) for a,s in [('J','direct'),('D','judgeD'),('Dx','judgeDx'),('Jrep','secondDirect'),('Grep','secondD')]}
   if k in audit:d['audit']=audit[k]['assessment']
   assert d['pred']['Dg']==d['pred']['Dx' if g['accept'] else 'D']
   assert not any(d['pred'][a] not in [0,1] for a in d['pred'])
  if follow:
   r=fp[k];g=r['batch']
   d['extra']={a:int(r[a]) for a in ('FD','FX','FR','FT','FM')}
   d['reasons']={a:clean(fres(a,g)[k]['evidence']) for a in d['extra']}
   for a in d['extra']:assert int(fres(a,g)[k]['passed'])==d['extra'][a]
   for a,src in [('FT','fresh'),('FM','masked')]:
    ss=fres(src,g)[k]['checks'];assert sha(json.dumps(ss,ensure_ascii=False,separators=(',',':'),sort_keys=True))==fr[k][a]
    d['summary'][a]=[clean(s) for s in ss]
  cards.append(d)
 cards.sort(key=lambda x:(x['id']!='web-320',x['area'],int(x['id'].split('-')[-1])))
 data=json.dumps(cards,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
 return (ROOT/'viewer.html.in').read_text().replace('[[[DATA]]]',data)
if __name__=='__main__':
 partial='--partial' in sys.argv
 p=(PRIVATE/'viewer-test.html') if partial else Path(sys.argv[1])
 p.write_text(build(not partial,'--follow' in sys.argv))
 print(p.name,p.stat().st_size)
