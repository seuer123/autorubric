from chart import *
from math import ceil
from decimal import Decimal,ROUND_HALF_UP
def label(v):
 x=Decimal(str(v)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
 return f'{x:+.2f}'.replace('-','−') if x else '0.00'
def axes(rows):
 lim=max(abs(z[x]) for z in rows for x in ['lo','hi'])
 step=2 if lim<=7 else 5 if lim<=19 else 10 if lim<=38 else 20
 return (max(2,ceil(lim/step+0.10))*step,step)
def make_plot(doc,para,path='outcome-fig.json'):
 rows=json.loads(Path(path).read_text())
 limit,step=axes(rows)
 title='主方法相对直接评判的准确率差及 95% 置信区间'
 def make_book(plot):
  bio=BytesIO()
  book=xlsxwriter.Workbook(bio,{'in_memory':True})
  ws=book.add_worksheet('Data')
  head=book.add_format({'font_name':ft,'font_size':11,'align':'center','bold':True,'bg_color':'#E1EEF3'})
  std=book.add_format({'font_name':ft,'font_size':11,'align':'left'})
  val=book.add_format({'font_name':ft,'font_size':11,'align':'right','num_format':'0.00'})
  ws.write_row(0,0,['任务范围','差值（百分点）','下界','上界','向右误差','向左误差','实例数','图中标签'],head)
  ws.set_column(0,0,25);ws.set_column(1,6,19);ws.set_column(7,7,37)
  for i,r in enumerate(rows,1):
   k=i+1;ws.write_string(i,0,r['name'],std)
   for j,x in enumerate(['delta','lo','hi'],1):ws.write_number(i,j,r[x],val)
   ws.write_formula(i,4,'=D%d-B%d'%(k,k),val,r['hi']-r['delta'])
   ws.write_formula(i,5,'=B%d-C%d'%(k,k),val,r['delta']-r['lo'])
   ws.write_number(i,6,r['n'])
   txt=r['name']+' ('+str(r['n'])+')  '+label(r['delta'])
   ws.write_formula(i,7,'=A%d&" ("&G%d&")  "&TEXT(B%d,"+0.00;-0.00;0.00")'%(k,k,k),std,txt)
  source=book.add_format({'font_name':ft,'font_size':10,'align':'left','valign':'vcenter','text_wrap':True})
  ws.merge_range('A11:H12','资料来源　AutoRubric 实例配对实验，第六章图 6-2。横线为按实例重采样 10,000 次的 95% 区间。重测不计入有效实例数。',source)
  if plot:
   n=len(rows);c=book.add_chart({'type':'bar'})
   c.add_series({'name':['Data',0,1],'categories':['Data',1,7,n,7],'values':['Data',1,1,n,1],
       'fill':{'color':'#85BEB0'},'border':{'none':True},'gap':85,
       'points':[{'fill':{'color':'#59A899' if i==0 else '#A7C6DD' if i<4 else '#B1D9D2'},'border':{'none':True}} for i in range(n)],
       'x_error_bars':{'type':'custom','plus_values':'=Data!$E$2:$E$'+str(n+1),'minus_values':'=Data!$F$2:$F$'+str(n+1),
         'plus_data':[r['hi']-r['delta'] for r in rows],'minus_data':[r['delta']-r['lo'] for r in rows],
         'line':{'color':'#163D59','width':1.3},'end_style':1}})
   c.set_chartarea({'border':{'none':True},'fill':{'color':'#FFFFFF'}})
   c.set_plotarea({'border':{'none':True},'fill':{'color':'#FFFFFF'}})
   c.set_x_axis({'name':'准确率差（百分点）','name_font':{'name':ft,'size':10,'color':'#16334C'},'min':-limit,'max':limit,'major_unit':step,'major_tick_mark':'none','num_format':'0','label_position':'low',
     'num_font':{'name':ft,'size':9,'color':'#334F65'},'line':{'color':'#CAD7E0'},'major_gridlines':{'visible':True,'line':{'color':'#DBE6EB','width':0.65}}})
   c.set_y_axis({'reverse':True,'num_font':{'name':ft,'size':9.5,'color':'#16334C'},'label_position':'low','line':{'color':'#526E80','width':.8},'major_tick_mark':'none','minor_tick_mark':'none'})
   c.set_legend({'none':True});ws.insert_chart('J2',c)
  book.close()
  return bio
 xml=ET.fromstring(ZipFile(make_book(True)).read('xl/charts/chart1.xml'))
 for z in xml.findall('.//{%s}latin'%ds):
  if z.getparent().find('{%s}ea'%ds) is None:z.addnext(ET.Element('{%s}ea'%ds,typeface='Songti SC'))
 for el in xml.findall('{%s}printSettings'%cs):xml.remove(el)
 rc=ET.Element('{%s}roundedCorners'%cs,val="0");xml.insert(1,rc)
 assert len(xml.findall('.//{%s}errBars'%cs))==1
 xpart=Part(PackURI('/word/embeddings/paired.xlsx'),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',make_book(False).getvalue(),doc.part.package)
 chart=Part(PackURI('/word/charts/chart3.xml'),'application/vnd.openxmlformats-officedocument.drawingml.chart+xml',None,doc.part.package)
 rid=chart.relate_to(xpart,RT.PACKAGE)
 ext=ET.Element('{%s}externalData'%cs,{'{%s}id'%rel:rid})
 ET.SubElement(ext,'{%s}autoUpdate'%cs,{'val':'0'});xml.append(ext)
 chart._blob=ET.tostring(xml,xml_declaration=True,encoding='UTF-8',standalone=True)
 cid=doc.part.relate_to(chart,RT.CHART)
 dra=parse_xml(f"""<w:drawing xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:wp="{wp}" xmlns:a="{ds}" xmlns:c="{cs}" xmlns:r="{rel}"><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="5870000" cy="3320000"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="24" name="{title}" descr="绿色及蓝色柱表示差值，带端线的横线为按实例重采样所得置信区间。"/><wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic><a:graphicData uri="{cs}"><c:chart r:id="{cid}"/></a:graphicData></a:graphic></wp:inline></w:drawing>""")
 para.add_run()._r.append(dra)
if __name__=='__main__':
 from docx import Document
 from paper import rows
 from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
 examples=[]
 for group in ['all','tau','web','coding']:
  for a,b in [('M','S'),('D','C')]:
   r=next(z for z in rows('history_pairs.csv') if z['k']=='5' and z['ignore_empty']=='0' and z['a']==a and z['b']==b and z['group']==group)
   examples.append(dict(name=group+' '+a+'−'+b,n=int(r['n']),delta=float(r['delta']),lo=float(r['lo']),hi=float(r['hi'])))
 Path('chart-sample.json').write_text(json.dumps(examples))
 d=Document();p=d.add_paragraph();p.alignment=AL.CENTER;make_plot(d,p,'chart-sample.json')
 d.save('chart-sample.docx')
