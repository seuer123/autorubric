from decimal import Decimal
def by2(name,a,b):
 rs=rows(name+'.csv');dst={(v[a],v[b]):v for v in rs}
 assert len(rs)==len(dst)
 return dst
def keyed(name,key='key'):
 rs=rows(name+'.csv');dst={v[key]:v for v in rs}
 assert len(dst)==len(rs)
 return dst
def ix(name,cols):
 rs=rows(name+'.csv');dst={tuple(v[c] for c in cols):v for v in rs}
 assert len(dst)==len(rs)
 return dst
def sg(x,plus=True):
 y=Decimal(str(x))
 if y==0:return '0.00'
 return ('+' if plus and y>0 else '')+f2(y).replace('-','−')
def pp(x):return sg(x)+' 个百分点'
def ci(z,fam=False):
 pr='family_' if fam else ''
 return sg(z[pr+'lo'],False)+' 至 '+sg(z[pr+'hi'],False)
def pval(v):
 z=Decimal(str(v))
 if z<Decimal('.001'):return '＜0.001'
 return f2(z,3)
def pphrase(v):
 a=pval(v)
 return ('p' if a.startswith('＜') else 'p＝')+a
def perc(v):return f2(v)+'%'
def ratio(x,n):return f'{int(x):,} / {int(n):,}'
def nice(a):return f'{int(a):,}'
def numof(a,k,d='all'):return int(SC[d,a][k])
def ncorrect(a,d='all'):return numof(a,'correct',d)
def arate(a,d='all'):return pct(ncorrect(a,d),numof(a,'n',d))
def stat(a,d='all'):return ratio(ncorrect(a,d),numof(a,'n',d))+'（'+arate(a,d)+'）'
def plusdiff(a,b,d='all'):return sg(CP[d,a,b]['delta'])
def ctext(a,b,d='all'):
 z=CP[d,a,b]
 return f"改对 {z['win']} 道，改错 {z['loss']} 道，准确率差为 {pp(z['delta'])}，95% 区间为 {ci(z)} 个百分点"
def marknum(n,a,color='blue'):return hi(n,color) if a else n
SC=by2('scores','group','method')
CP=ix('comparisons',['group','a','b'])
QA=by2('rubric_scores','group','method')
QP=ix('quality_paired',['group','a','b'])
ED=ix('error_directions',['group','a','b'])
AC=ix('conditional_comparisons',['group','a','b'])
GT=by2('gate_counts','group','arm')
FB=by2('feedback_counts','group','arm')
RP=keyed('repeat_counts','group')
US=keyed('costs','name')
TT=keyed('usage','stage')
REF=keyed('references')
PRED=keyed('predictions')
DIF=ix('different_selection',['group','a','b'])
grp=CP['all','Dg','J']
assert sum(int(z['target']) for z in REF.values())==136 and len(REF)==len(PRED)==321
assert len(next(iter(PRED.values())))==23
def make_intervals():
 items=[]
 for name,g,a,b in [('全部实例','all','Dg','J'),('客服','tau','Dg','J'),('网页','web','Dg','J'),('代码','coding','Dg','J'),('严格验证条件','strict','Dg','J'),('排除已接触实例','unflagged','Dg','J'),('排除空修改','exclude_empty','Dg','J'),('重新分批复测','all','Grep','Jrep')]:
  z=(AC if g=='exclude_empty' else CP)[g,a,b]
  items.append(dict(name=name,n=int(z['n']),delta=float(z['delta']),lo=float(z['lo']),hi=float(z['hi'])))
 Path('outcome-fig.json').write_text(json.dumps(items,ensure_ascii=False,indent=2))

make_intervals()
