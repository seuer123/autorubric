from pathlib import Path
import json,csv,re,html,sys,hashlib,itertools
import xml.etree.ElementTree as ET
from decimal import Decimal,ROUND_HALF_UP
from collections import Counter,defaultdict
from statistics import mean
from bibliography import title,refs
E=Path(__file__).resolve().parents[3]/'experiments'
V=E/'astra_v3_20261220'
def rd(n):return json.loads((V/n).read_text())
def rows(n):
 with (V/n).open(newline='') as f:return list(csv.DictReader(f))
H=rd('history_summary.json')
A=rows('adaptive_selection.csv')
L=[];cites=[];pics=[];formulas=[]
def add(s):L.append(s)
def chap(t):add('<h1>'+t+'</h1>')
def sub(t):add('<h2>'+t+'</h2>')
def p(t,align=''):add('<p'+(' align="'+align+'"' if align else '')+'>'+t+'</p>')
def hi(t,c='blue'):return '<span background-color="light-'+c+'"><b>'+t+'</b></span>'
def table(caption,head,body,widths,shade=None):
 assert len(widths)==len(head) and sum(widths)<=820,(caption,widths)
 p('<b>'+caption+'</b>','center')
 def row(cells,tag):
  assert len(cells)==len(head),caption
  attr=' background-color="light-gray"' if tag=='th' else ''
  return '<tr>'+''.join(f'<{tag}{attr} vertical-align="middle"><p>{x}</p></{tag}>' for x in cells)+'</tr>'
 add('<table><colgroup>'+''.join(f'<col width="{x}"/>' for x in widths)+'</colgroup><thead>'+row(head,'th')+'</thead><tbody>'+''.join(row(r,'td') for r in body)+'</tbody></table>')
def fig(fname,cap,source=None):
 pics.append((fname,cap))
 add('<img path="@./'+fname+'.png" width="790"/>')
 p('<b>'+cap+'</b>','center')
 if source:p(source,'center')
def f2(x,d=2):
 return str(Decimal(str(x)).quantize(Decimal(1).scaleb(-d),rounding=ROUND_HALF_UP))
def pct(x,n,d=2):return f2(Decimal(str(x))*100/Decimal(str(n)),d)+'%'
def val(x,n=321,d=2):return str(x)+'/'+str(n)+'（'+pct(x,n,d)+'）'
def ref(*ns):
 for i in ns:
  if i not in cites:cites.append(i)
 return ''.join(f'<a href="{html.escape(refs[i-1][-1],quote=True)}">[{cites.index(i)+1}]</a>' for i in ns)
def eq(tex,num):
 assert num not in [v for _,v in formulas]
 formulas.append((tex,num))
 p('<latex>'+html.escape(tex,quote=False)+'</latex>　（'+num+'）','center')
def sources():
 chap('参考文献与数据来源')
 for i,k in enumerate(cites,1):
  a,t,j,x=refs[k-1]
  p('['+str(i)+'] '+a+' <a href="'+html.escape(x,quote=True)+'">'+html.escape(t)+'</a>'+(' ' if t.endswith('?') else '. ')+j+('。' if k==13 else '.'))
def write(version):
 x='\n'.join(L)
 root=ET.fromstring('<doc>'+x+'</doc>')
 assert not re.search('TODO|待填|占位符|xxx|TBC',x)
 Path(version+'.xml').write_text(x)
 Path(version+'.txt').write_text('\n'.join(''.join(i.itertext()) for i in root))
 print(version,'len',len(''.join(root.itertext())),'汉字',len(re.findall('[\u4e00-\u9fff]',x)),'references',cites,'pictures',pics)
 print(Counter(i.tag for i in root))
 Path(version+'-formulas.json').write_text(json.dumps(formulas,ensure_ascii=False,indent=2))
def runpiece(n):exec(compile(Path(n+'.py').read_text(),n+'.py','exec'),globals())
