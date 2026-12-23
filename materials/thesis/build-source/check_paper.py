from oldio import parse,flat
from pathlib import Path
from collections import Counter
import re,sys,json,html
n=sys.argv[1] if len(sys.argv)>1 else 'thesis'
x=Path(n+'.xml').read_text()
tree=parse(x)
body=Path(n+'.txt').read_text()
def en(e):return ''.join(e.itertext())
eqs=json.loads(Path(n+'-formulas.json').read_text())
assert len(eqs)==len(list(tree.iter('latex')))
assert len({q[1] for q in eqs})==len(eqs)
for tex,no in eqs:
 a=next(z for z in tree if z.find('latex') is not None and z.find('latex').text==tex)
 assert en(a).endswith('（'+no+'）')
assert all(z in {q[1] for q in eqs} for z in re.findall('式（([0-9]+-[0-9]+)）',body))
assert '；' not in body and '待填' not in body and '内部讨论稿' not in body
for b in tree:
 if b.tag=='img':
  assert Path(b.get('path').replace('@./','')).is_file()
  assert b.get('width') and int(b.get('width'))<=850
refstart=next(i for i,v in enumerate(tree) if flat(v)=='参考文献与数据来源')
req=list(tree[:refstart]);pub=tree[refstart+1:]
assert len(pub)==20
links={i:r.find('a').get('href') for i,r in enumerate(pub,1)}
seen={}
for t in req:
 for e in t.iter('a'):
  no=int(e.text.strip('[]'))
  assert links[no]==e.get('href')
  seen.setdefault(no,0);seen[no]+=1
assert list(seen)==list(range(1,len(pub)+1))
print('sources',len(pub),'citations',sum(seen.values()))
f=[en(z) for z in req if z.tag=='p']
for typ in ['图','表']:
 ids=[r[0] for t in f if (r:=re.findall('^'+typ+' ([0-9]+-[0-9]+)　',t))]
 listed=set(re.findall(typ+' ([0-9]+-[0-9]+)',body))
 assert set(ids)==listed and len(set(ids))==len(ids),(typ,ids,listed)
 print(typ,ids)
 if n=='thesis':
  assert len(ids)==len(tree.findall({'图':'img','表':'table'}[typ]))
  for c in range(1,8):
   sub=[int(i.split('-')[-1]) for i in ids if i.startswith(str(c)+'-')]
   assert sub==list(range(1,len(sub)+1)),(typ,c,sub)
qs=[en(z) for z in tree if z.tag=='h2']
if n=='thesis':
 assert len(tree.findall('h1'))==10
 for i in range(1,8):
  group=[int(s.split('　')[0].split('.')[1]) for s in qs if s.startswith(str(i)+'.')]
  assert group==list(range(1,len(group)+1)),group
assert all(len(t.find('colgroup'))==len(r) for t in tree.findall('table') for r in t.findall('.//tr'))
print(len(qs),'sections',len(list(tree.iter('span'))),'highlights',len(eqs),'equations')
print('table cells',len(list(tree.iter('td')))+len(list(tree.iter('th'))))
print('repeated sentences',[z[:70] for z,n in Counter(f).items() if n>1 and len(z)>12])
print('non-reference colon',[(en(z)[:28]) for z in req if '：' in en(z)])
