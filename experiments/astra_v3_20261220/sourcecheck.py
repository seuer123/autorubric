"""Reconstruct all 321 evaluation views and flag identical deliverables, not outcome values."""
import sys,json,collections
from materials import ROOT,T,V,RUNS,rows,write,read,bi
from batchio import load,sha,dump
from pathlib import Path
sys.path.insert(0,str(V))
import prepare as orig
def submission(d,dom):
 if dom=='tau':return dump(d['steps'])
 if dom=='coding':return d['artifacts']['model_patch']
 for a in d['steps'][1::2]:
  if a.get('tool_name')=='stop':return str(a.get('arguments',{}).get('answer',''))
 return None
def main():
 idx={v['id']:v for v in rows(RUNS/'index.csv')}
 prior={v['query_id']:v for v in rows(T/'blind_index.csv')}
 a=load('queries');check=[];selected={e['key']:e for e in rows(ROOT/'selection5.csv')}
 for r in rows(ROOT/'private/keys.csv'):
  k=r['key'];i=r['query'];t=r['task'];dom=r['domain'];q=read(RUNS/(i+'.json'))
  assert q['job']['task_id']==t and q['job']['role']=='query'
  h=[read(RUNS/(j+'.json')) for j in r['jobs'].split('|')]
  if dom=='tau':
   obs='Domain '+r['group']+'\n'+bi.projected(q['steps'],False)+'\n'
   assert prior[i]['query_hash']==sha(obs)
   assert (T/'private/blind/policy'/(r['group']+'.txt')).read_text()==load('policies')[r['group']]
  else:_,obs=orig.visible(idx[i],dom,True)
  assert obs==a[k]['obs']
  query=submission(q,dom)
  equal=[str(j+1) for j,e in enumerate(h) if query is not None and submission(e,dom)==query]
  same=sum(q['steps']==e['steps'] for e in h)
  check.append(dict(key=k,domain=dom,identical_steps=same,delivery_available=int(query is not None),nonempty=int(bool(query)),same_delivery=len(equal),same_in_D=sum(j in selected[k]['D_set'] for j in equal)))
 assert len(check)==321
 write(ROOT/'evidence_audit.csv',check)
 for group in ('tau','web','coding'):
  g=[r for r in check if r['domain']==group]
  print(group,'queries',len(g),'any matching steps',sum(r['identical_steps']>0 for r in g),'matching delivery',sum(r['same_delivery']>0 for r in g),'selected',sum(r['same_in_D']>0 for r in g),'nonempty matching',sum(bool(r['nonempty'] and r['same_delivery']) for r in g),'unavailable',sum(r['delivery_available']==0 for r in g))
if __name__=='__main__':main()
