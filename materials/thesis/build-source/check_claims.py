from paper import *
def runpiece(n):exec(compile((Path(__file__).parent/(n+".py")).read_text(),n+".py","exec"),globals())
from fractions import Fraction
def counts(rs,field):return sum(int(r[field]) for r in rs)
def total(rs,keys):return tuple(counts(rs,s) for s in keys.split())
u={k:rows('selection'+str(k)+'.csv') for k in range(2,6)}
z=rows('signals.csv')
assert len(z)==321
assert Counter(x['nvariants'] for x in u[5])=={'2':104,'3':189,'4':28}
assert sum('?' in x['votes'] for x in z)==147
assert max(len(x['votes'].split('|')) for x in z)==4
assert sum(int(x['available'])>0 for x in u[5])==217
assert total(u[5],'available D_d C_d D_c D_hist C_hist R_hist distinct D_length')==(562,562,465,1520,175,172,140,66,1776040)
assert total(u[2],'D_d C_d D_hist C_hist distinct')==(549,200,108,129,162)
assert total(u[3],'D_d C_d D_c C_c')==(562,357,1469,1520)
assert total(A,'n D_length')==(856,1051035)
assert Counter(int(r['n']) for r in A)=={2:158,3:115,4:45,5:3}
assert total(rows('solver_checks.csv'),'shortest tight complete')==(973378,113,174)
cf=rows('certificates.csv')
assert sum(x['singleton']!='' for x in cf)==45 and len(cf)==counts(cf,'certified')==321
assert all(x['domain']=='tau' for x in cf if x['minimum']=='5')
assert len([x for x in cf if x['complete']=='1' and x['minimum']=='5'])==2
assert total(u[5],'M_hist S_hist')==(170,106)
assert sum(r['M_hist']==r['S_hist']=='1' for r in u[5])==84
assert total([r for r in u[5] if r['domain']=='coding'],'M_ne S_ne')==(8,6)
for n,exp in [(2,('20.28','40.35','32.40')),(5,('46.52','54.07','54.77'))]:
 r=next(r for r in rows('tie_summary.csv') if r['group']=='all' and int(r['n'])==n)
 assert tuple(f2(r[k+'_hist']) for k in 'RCD')==exp
i={v['key']:v for v in z}
for d,exp in [('tau',(347,433,165,74)),('web',(317,804,103,73)),('coding',(146,550,24,45))]:
 ys=[i[v['key']]['outcomes'] for v in u[5] if v['domain']==d]
 assert tuple(''.join(ys).count(t) for t in '10?')+(sum('1' in y and '0' in y for y in ys),)==exp
e=rows('evidence_audit.csv')
assert sum(int(r['same_delivery'])>0 for r in e)==56
assert sum(int(r['identical_steps']) for r in e)==0
assert len([r for r in e if r['domain']=='web' and int(r['same_delivery'])])==10
assert len([r for r in e if r['nonempty']=='0' and int(r['same_delivery']) and r['domain']=='coding'])==34
for x in ['tau-airline-5','tau-retail-17','web-320']:
 s=next(v for v in u[5] if v['task']==x)
 k=s['key'];print(x,i[k]['votes'],next(r for r in cf if r['key']==k)['selected'])
 if x=='web-320':
  t=next(v for v in u[2] if v['key']==k)
  assert [t['C_set'],t['D_set'],s['D_set']]==['t38','t69','t13489']
 if x=='tau-airline-5':assert i[k]['votes']=='000001000|001011000|011111000|011111010'
print('passed history assertions')
if '--history' in sys.argv:sys.exit()
runpiece('results_data')
for nm,n in [('tau',82),('web',111),('coding',68)]:
 assert len([v for v in REF.values() if v['domain']==nm and v['strict']=='1'])==n
assert numof('J','n','unflagged')==274 and numof('J','n','empty')==34
assert sum(int(i['previous']) for i in REF.values())==47
t=ET.fromstring('<doc>'+Path('thesis.xml').read_text()+'</doc>')
def strip(x):return re.sub(r'\s+','',''.join(x.itertext())).replace(',','')
ts={int(re.match('表6-([0-9]+)',strip(t[k-1]))[1]):[[strip(e) for e in line] for line in z.findall('.//tr')][1:] for k,z in enumerate(t) if z.tag=='table' and strip(t[k-1]).startswith('表6-')}
def direct(a,g='all'):
 return sum(v['target']==PRED[k][a] for k,v in REF.items() if g=='all' or v['domain']==g)
def cm(a,g='all'):
 return pct(direct(a,g),sum(g=='all' or v['domain']==g for v in REF.values()))
for num,arms in [(2,'J T S M R C D U Rg Dg'),(7,'R2 C2 D2 Ra Ca Da D'),(8,'D Dx Dg Dw R Rx Rg Rw')]:
 assert len(ts[num])==len(arms.split())
 for z,m in zip(ts[num],arms.split()):
  cf=[str(direct(m)),cm(m)]
  if num==2:assert z[4:6]==cf
  else:assert z[-2:]==cf
  if num in (2,7):
   for k,g in enumerate(['tau','web','coding'],1 if num==2 else 2):assert z[k]==cm(m,g)
for z,(a,b) in zip(ts[3],[('Dg','J'),('D','C'),('D','R'),('Dg','D'),('Dg','Rg')]):
 w=sum(v['target']==PRED[k][a]!=PRED[k][b] for k,v in REF.items())
 l=sum(v['target']==PRED[k][b]!=PRED[k][a] for k,v in REF.items())
 assert z[1:4]==[str(w),str(l),sg(100*(w-l)/321)]
qa={v['key']:v for v in rows('rubric_audit.csv')}
for z,arm in zip(ts[9],'T S M R C D U Ux Dx Dg'.split()):
 expected=mean(Fraction(int(v[arm+'_covered']),int(v['obligations'])) for v in qa.values())
 assert z[3]==pct(expected.numerator,expected.denominator)
for z,sub in zip(ts[10],['customer_stop','transfer','exact_match','must_include','nonempty','empty']):
 ids=[k for k,v in REF.items() if v['detail']==sub]
 assert z[1:4]==[str(len(ids))]+[pct(sum(REF[k]['target']==PRED[k][a] for k in ids),len(ids)) for a in ('J','Dg')]
assert len(ts)==14 and len(ts[11])==7 and len(ts[14])==8
print('Manuscript tables 6-2/3/7/8/9/10 confirmed against per-task records')
