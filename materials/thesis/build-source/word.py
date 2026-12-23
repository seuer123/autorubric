import re,sys,json
from pathlib import Path
import xml.etree.ElementTree as ET
from docx import Document
from docx.shared import Pt,Inches,RGBColor
from docx.oxml import OxmlElement as O
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.enum.style import WD_STYLE_TYPE as ST
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL,WD_TAB_ALIGNMENT,WD_TAB_LEADER
import chart
from copy import deepcopy
from zipfile import ZipFile
from lxml import etree as ET2
from docx.shared import Mm
Path('rebuilt').mkdir(exist_ok=True)
partial='--sample' in sys.argv
dest=Path('sample.docx') if partial else Path('rebuilt/AutoRubric.docx')
key='excerpt' if partial else 'thesis'
root=ET.fromstring('<doc>'+Path(key+'.xml').read_text()+'</doc>')
mx=ET2.fromstring(ZipFile('math.docx').read('word/document.xml'))
mathns={'m':'http://schemas.openxmlformats.org/officeDocument/2006/math'}
eqs=mx.xpath('.//m:oMath',namespaces=mathns)
mathlist=json.loads(Path(key+'-formulas.json').read_text())
assert [m.text for m in root.iter('latex')]==[z[0] for z in mathlist]
assert len(eqs)==len(mathlist)
equations={z[0]:a for z,a in zip(mathlist,eqs)}
if partial:
 root.insert(0,ET.fromstring('<title>基于执行轨迹的智能体评测准则生成方法设计与实现</title>'))
 root.insert(1,ET.fromstring('<p align="center">硕士学位论文初稿　　王湘源　　电子信息　　2026 年 12 月</p>'))
def alltext(e):return ''.join(e.itertext())
chap=[alltext(e) for e in root if e.tag=='h1'][(0 if partial else 2):]
outline=[alltext(e) for e in root if e.tag=='h2' or (e.tag=='h1' and alltext(e) in chap)]
assert len(outline)==len(set(outline))
pages=json.loads(Path('indices.json').read_text()) if Path('indices.json').exists() else {}
d=Document();sec=d.sections[0];sec.page_width=Mm(210);sec.page_height=Mm(297)
sec.left_margin=sec.right_margin=Mm(22.5);sec.top_margin=sec.bottom_margin=Mm(24)
sec.footer_distance=Inches(.45)
d.core_properties.title=root[0].text;d.core_properties.author='王湘源'
d.core_properties.subject='电子信息硕士学位论文初稿'
d.core_properties.keywords='智能体评测,执行轨迹,评测准则,样例选择,AutoRubric'
d.core_properties.comments=''
def attr(o,tag,**attrs):
 e=O('w:'+tag);o.append(e)
 for k,v in attrs.items():e.set(qn('w:'+k),str(v))
 return e
def style(name,pt,bold,bef,aft,leading,east='Songti SC',color='141C22'):
 st=d.styles[name] if name in d.styles else d.styles.add_style(name,ST.PARAGRAPH)
 if name!='Normal':st.base_style=d.styles['Normal']
 st.font.name='Times New Roman';st.font.size=Pt(pt);st.font.bold=bold;st.font.italic=False;st.font.color.rgb=RGBColor.from_string(color)
 fonts=st.element.rPr.rFonts
 for k in list(fonts.attrib):
  if 'theme' in k.lower():del fonts.attrib[k]
 fonts.set(qn('w:eastAsia'),east)
 for b in st.element.xpath('./w:pPr/w:pBdr'):b.getparent().remove(b)
 pf=st.paragraph_format;pf.space_before=Pt(bef);pf.space_after=Pt(aft);pf.line_spacing=Pt(leading);pf.widow_control=True
 if name in ['Title','Heading 1','Heading 2','Intro','Contents heading']:
  pf.keep_with_next=True;pf.keep_together=True
 pp=st.element.get_or_add_pPr()
 attr(pp,'snapToGrid',val=0)
 return st
style('Normal',12,False,0,5,19.2)
style('Title',18,True,0,9,30,'Heiti SC','000000')
style('Heading 1',15.5,True,14,8,25,'Heiti SC','000000')
style('Heading 2',13,True,8,6,22,'Heiti SC','000000')
style('Intro',11.5,False,2,11,19,'Songti SC','384655')
style('English abstract',12,False,0,10,20.0)
style('Contents heading',15,True,0,13,25,'Heiti SC','000000')
style('Contents entry',11.5,False,0,3,20)
style('Caption',10.5,True,6,5,17,'Songti SC','192D3C')
style('Source',10,False,0,4,14,'Songti SC','4B5F6C')
style('Reference',11.5,False,0,9,18.5)
style('Figure',11,False,2,1,16)
style('Equation',12,False,3,6,19)
style('Table text',10.5,False,0,0,15.25)
style('Footer',10.5,False,0,0,16,'Songti SC','4B5F6C')
def field(p,code,result):
 f=attr(p.add_run()._r,'fldChar',fldCharType='begin')
 i=attr(p.add_run()._r,'instrText')
 i.set(qn('xml:space'),'preserve');i.text=' '+code+' '
 attr(p.add_run()._r,'fldChar',fldCharType='separate');p.add_run(str(result));attr(p.add_run()._r,'fldChar',fldCharType='end')
foot=sec.footer.paragraphs[0];foot.alignment=AL.CENTER;field(foot,'PAGE',1)
colors={'light-green':'D9F3E6','light-blue':'DDEDFD','light-yellow':'FFF0C5'}
def content(p,e,sz=None,strong=False,bg=None):
 bg=colors.get(e.get('background-color'),bg);strong=strong or e.tag=='b'
 def run(t):
  if not t:return
  r=p.add_run(('\u2060' if e.tag=='a' and t.startswith('[') else '')+t)
  if strong:r.bold=True
  if sz:r.font.size=Pt(sz)
  if bg:attr(r._r.get_or_add_rPr(),'shd',fill=bg)
  if e.tag=='a':
   l=O('w:hyperlink'); l.set(qn('r:id'),p.part.relate_to(e.get('href'),RT.HYPERLINK,is_external=True))
   r.font.color.rgb=RGBColor.from_string('164F79')
   if re.fullmatch(r'\[\d+\]',t):r.font.superscript=True
   l.append(r._r);p._p.append(l)
 run(e.text)
 for ch in e:
  if ch.tag=='br':p.add_run().add_break()
  elif ch.tag=='latex':p._p.append(deepcopy(equations[ch.text]))
  else:content(p,ch,sz,strong,bg)
  run(ch.tail)
def toc():
 for i,t in enumerate(outline):
  if i==0 or t.startswith('第五章　'):
   p=d.add_paragraph('目　录' if i==0 else '目　录（续）',style='Contents heading')
   p.alignment=AL.CENTER;p.paragraph_format.page_break_before=True
  p=d.add_paragraph(style='Contents entry')
  if t in chap:p.paragraph_format.space_before=Pt(7)
  else:p.paragraph_format.left_indent=Pt(20)
  p.paragraph_format.tab_stops.add_tab_stop(Inches(6.45),WD_TAB_ALIGNMENT.RIGHT,WD_TAB_LEADER.DOTS)
  a=attr(p._p,'hyperlink',anchor='Section'+str(i))
  r=p.add_run(t);r.bold=t in chap;r.font.color.rgb=RGBColor.from_string('152C3F');a.append(r._r)
  p.add_run('\t');field(p,'PAGEREF Section'+str(i)+' \\h',pages.get(t,i+3))
def table(e):
 w=[int(i.get('width')) for i in e.find('colgroup')]
 w={69:[92,110,110,140,150,150],81:[95,119,77,77,104,290],224:[194,84,84,84,109,109,71,71],332:[194,84,84,84,109,109,71,71],229:[200,92,92,76,161,91,108],238:[94,99,99,110,110,91,186],264:[199,108,86,86,86,108,114],280:[244,148,81,81,111,125],322:[92,74,108,108,92,92,71,180]}.get(k,w)

 t=d.add_table(rows=0,cols=len(w));t.autofit=False
 for col,width in zip(t.columns,w):col.width=Inches(6.5*width/sum(w))
 b=attr(t._tbl.tblPr,'tblBorders')
 for side in ('top','left','right','bottom','insideH','insideV'):attr(b,side,val='single',sz=5,color='D9D9D9')
 mar=attr(t._tbl.tblPr,'tblCellMar')
 for side,v in zip(('top','left','bottom','right'),(66,79,66,79)):attr(mar,side,w=v,type='dxa')
 rows=e.findall('.//tr');sz=9.7 if len(w)>=6 else 10 if len(w)>=4 else 10.5
 for i,row in enumerate(rows):
  rr=t.add_row();pr=rr._tr.get_or_add_trPr();attr(pr,'cantSplit')
  if not i:attr(pr,'tblHeader')
  for j,(cell,ce) in enumerate(zip(rr.cells,row)):
   cell.width=t.columns[j].width;cell.vertical_alignment=1
   if not i:attr(cell._tc.get_or_add_tcPr(),'shd',fill='E3EFF5')
   p=cell.paragraphs[0];p.style='Table text';pf=p.paragraph_format
   if i<len(rows)-1:pf.keep_with_next=True
   if j and all(re.match(r'[+\-−0-9持（—＜]',alltext(x[j])) for x in rows[1:]):p.alignment=AL.RIGHT
   content(p,ce[0],sz,not i)
  
section='';after_table=False
for k,e in enumerate(root):
 t=alltext(e)
 if e.tag=='table':
  table(e);after_table=True;continue
 if e.tag=='img':
  p=d.add_paragraph(style='Figure');p.alignment=AL.CENTER;pf=p.paragraph_format;pf.line_spacing=1.0;pf.keep_with_next=True;pf.keep_together=True
  name=Path(e.get('path').split('@')[-1]).stem
  if name=='intervals':
   from interval_chart import make_plot
   make_plot(d,p)
  elif name=='budgets':
   for i,(dom,description) in enumerate([('d','保留的条件分歧比例'),('h','兼有成功与失败轨迹的实例占比')],1):chart.make(dom,description,d,p,i)
  else:
   di=p.add_run().add_picture(name+'.png',width=Inches(6.44))
   di._inline.docPr.set('descr',alltext(root[k+1]))
  continue
 if e.tag=='h1':
  section=t
  if t==chap[0] and not partial:toc()
 if e.tag=='title':st='Title'
 elif e.tag=='h1':st='Heading 1'
 elif e.tag=='h2':st='Heading 2'
 elif k==1:st='Intro'
 elif re.match(r'[表图] \d-\d+　',t):st='Caption'
 elif e.find('latex') is not None:st='Equation'
 elif t.startswith(('资料来源　','数据来源　','注　')):st='Source'
 elif section=='Abstract':st='English abstract'
 elif section==chap[-1]:st='Reference'
 else:st='Normal'
 p=d.add_paragraph(style=st);pf=p.paragraph_format
 if e.get('align')=='center' or st in ('Title','Heading 1','Caption'):p.alignment=AL.CENTER
 if st=='Heading 1':
  if t in chap or t=='Abstract':
   pf.page_break_before=True;pf.space_before=Pt(0)
 if e.tag in ('h1','h2') and t in outline:
  ix=outline.index(t);attr(p._p,'bookmarkStart',id=ix+1,name='Section'+str(ix))
 if st=='Normal' and e.get('align')!='center':
  if not t.startswith('关键词'):pf.first_line_indent=Pt(24)
  p.alignment=AL.JUSTIFY
 if st=='Equation':
  p.alignment=AL.CENTER;pf.line_spacing=1.2;pf.keep_together=True
 if st in ('Normal','English abstract') and k+1<len(root) and root[k+1].find('latex') is not None:
  pf.keep_with_next=True
 if st=='English abstract' and e.get('align')=='center':
  pf.keep_with_next=True;pf.keep_together=True
 if st=='Source' or t.startswith(('历史执行结果反馈的作用。','文字匹配与评判依据的差异。','结果验证与过程合规。')):pf.keep_together=True
 if st=='Heading 2' and t.startswith(('5.5　','6.2　','6.7　','6.9　','6.10　','6.11　')):
  pf.page_break_before=True;pf.space_before=Pt(0)
 if st=='Reference':
  pf.left_indent=Pt(24);pf.first_line_indent=Pt(-24);pf.keep_together=True
 if st=='Caption':
  if t.startswith('表'):pf.keep_with_next=True
  if t.startswith('图 ') and k+1<len(root) and alltext(root[k+1]).startswith(('资料来源　','数据来源　')):pf.keep_with_next=True;pf.space_after=Pt(2)
 if st=='Normal' and section=='摘　要':
  pf.line_spacing=Pt(20);pf.space_after=Pt(7)
 if after_table:pf.space_before=Pt(6)
 after_table=False
 content(p,e)
 if e.tag in ('h1','h2') and t in outline:attr(p._p,'bookmarkEnd',id=outline.index(t)+1)
d.save(dest)
print(dest.name,dest.stat().st_size)
