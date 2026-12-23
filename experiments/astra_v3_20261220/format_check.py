"""Flag fragile string comparisons for sensitivity analysis without relabelling tasks."""
import re,unicodedata,json,hashlib,sys,importlib.util
from pathlib import Path
from materials import ROOT,T,V,RUNS,rows,write,read,bi
from batchio import sha
def normal(t):
 t=unicodedata.normalize('NFKC',t).replace('′′','"').replace('”','"')
 t=' '.join(t.split())
 t=re.sub(r'(?<![0-9.,])([0-9]{1,3}(?:,[0-9]{3})+)(?![0-9,])',lambda m:m.group(1).replace(',',''),t)
 t=re.sub(r'(?<!\d)(\d+(?:\.\d+)?)\s*"?\s*[xX×*]\s*(\d+(?:\.\d+)?)(?:\s*")?',r'\1x\2',t)
 return t
def main():
 assert normal('16"x24"')==normal('16 × 24')==normal('16 * 24')=='16x24'
 assert normal('$1,001,027.35')=='$1001027.35' and normal('1,24 5,6 2.3')=='1,24 5,6 2.3'
 mod=importlib.util.spec_from_file_location('original',T/'web/score.py');f=importlib.util.module_from_spec(mod);mod.loader.exec_module(f)
 criteria=ROOT.parent/'reference_contrast_20261214/private/web/criteria.jsonl'
 assert sha(criteria.read_bytes())=='58695a07ffce20096ba3eb1f30529a2171b3313f46a2e3081179477e1c6374b3'
 x={r['task_id']:r['eval']['reference_answers'] for r in map(json.loads,criteria.open()) if 'reference_answers' in r['eval']}
 refs={v['key']:v for v in rows(ROOT/'references.csv')}
 out=[]
 for r in rows(ROOT/'private/keys.csv'):
  if r['domain']!='web':continue
  k=r['key'];task=r['task']
  rec=read(RUNS/(r['query']+'.json'))
  assert rec.pop('sha256')==bi.checksum(rec) and rec['job']['task_id']==task
  stop=rec['steps'][-2];assert stop['tool_name']=='stop'
  ans=stop['arguments']['answer'];rule=x[task];mode=refs[k]['detail']
  assert list(rule)==[mode]
  raw=f.match(rule,ans);assert raw is not None and int(raw)==int(refs[k]['target'])
  terms=rule[mode];v=normal(terms) if isinstance(terms,str) else [normal(x) for x in terms]
  alt=f.match({mode:v},normal(ans))
  assert all(v) and alt is not None
  out.append(dict(key=k,task=task,mode=mode,original=int(raw),normalized_match=int(alt),flag=int(not raw and alt),normalized_disagreement=int(raw!=alt)))
 assert len(out)==136
 write(ROOT/'format_check.csv',out)
 print('checked',len(out),'marked',[(v['task'],v['original'],v['normalized_match']) for v in out if v['normalized_disagreement']])
if __name__=='__main__':main()
