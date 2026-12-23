from pathlib import Path
from docx.oxml import parse_xml
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from lxml import etree as ET
from io import BytesIO
from zipfile import ZipFile
import xlsxwriter,json
data=json.load(open('chart-data.json'))
cs='http://schemas.openxmlformats.org/drawingml/2006/chart'
rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
ds='http://schemas.openxmlformats.org/drawingml/2006/main'
wp='http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
ft='Times New Roman'
def make(dom,name,doc,para,num):
    a=data[dom];desc=name
    def workbook(inc_chart):
        bio=BytesIO()
        book=xlsxwriter.Workbook(bio,{'in_memory':True})
        s=book.add_worksheet('Data')
        head=book.add_format({'font_name':ft,'font_size':11,'align':'center','bold':True,'bg_color':'#E1EEF3'})
        center=book.add_format({'font_name':ft,'font_size':11,'align':'center'})
        numeric=book.add_format({'font_name':ft,'font_size':11,'align':'right','num_format':'0.00%'})
        s.write_row(0,0,['轨迹数量（条）','分歧选择','状态覆盖'],head)
        for i,(ma,si) in enumerate(zip(a['D'],a['C']),1):
            s.write_string(i,0,f'{i+1}条',center)
            s.write_number(i,1,ma/100,numeric)
            s.write_number(i,2,si/100,numeric)
        s.set_column(0,2,20)
        source=book.add_format({'font_name':ft,'font_size':10,'align':'left','valign':'vcenter','text_wrap':True})
        details='各条数组合区分的候选对总数占全部 562 对的比例。' if dom=='d' else '兼有可验证成功与失败轨迹的实例占全部 321 个实例的比例。'
        s.merge_range('A7:C8',f'资料来源　AutoRubric 轨迹集，从每个实例的九条历史轨迹中按指定数量选择。{details}',source)
        s.set_row(6,26);s.set_row(7,28)
        if inc_chart:
            c=book.add_chart({'type':'line'})
            for j,(color,dash,mark,where) in enumerate([('#007867','solid','circle','above' if dom=='d' else 'below'),('#315B9F','dash','square','below' if dom=='d' else 'above')],1):
                c.add_series({'name':['Data',0,j],'categories':['Data',1,0,4,0],'values':['Data',1,j,4,j],
                  'line':{'width':1.65,'color':color,'dash_type':dash},
                  'marker':{'type':mark,'size':4,'border':{'color':color},'fill':{'color':color}},
                  'data_labels':{'value':True,'position':where,'num_format':'0.0%','font':{'name':ft,'size':8.0,'color':color,'bold':True}}})
            c.set_title({'name':desc,'name_font':{'name':ft,'size':10,'bold':True,'color':'#16334C'}})
            c.set_chartarea({'border':{'none':True},'fill':{'color':'#FFFFFF'}})
            c.set_plotarea({'border':{'none':True},'fill':{'color':'#FFFFFF'}})
            c.set_x_axis({'num_font':{'name':ft,'size':9,'color':'#2D475C'},'line':{'color':'#BBCBD2'}, 'major_tick_mark':'none','minor_tick_mark':'none','position_axis':'between'})
            c.set_y_axis({'min':0,'max':1.12,'major_unit':0.25,'num_font':{'name':ft,'size':8,'color':'#35526A'},'num_format':'0%','major_tick_mark':'none','line':{'none':True},'major_gridlines':{'visible':True,'line':{'color':'#DBE6EB','width':0.65}}})
            c.set_legend({'position':'bottom','font':{'name':ft,'size':8.5}})
            s.insert_chart('E1',c)
        book.close()
        return bio
    xml=ET.fromstring(ZipFile(workbook(True)).read('xl/charts/chart1.xml'))
    for z in xml.findall('.//{%s}latin'%ds):
        if z.getparent().find('{%s}ea'%ds) is None:z.addnext(ET.Element('{%s}ea'%ds,typeface='Songti SC'))
    for label in xml.findall('.//{%s}dLbls'%cs):
        label.find('{%s}showVal'%cs).addprevious(ET.Element('{%s}showLegendKey'%cs,val='0'))
        for name1 in ('showCatName','showSerName','showPercent','showBubbleSize','showLeaderLines'):
            ET.SubElement(label,'{%s}%s'%(cs,name1),val='0')
    for el in xml.findall('{%s}printSettings'%cs):
        xml.remove(el)
    rc=ET.Element('{%s}roundedCorners'%cs,val="0");xml.insert(1,rc)
    xpart=Part(PackURI('/word/embeddings/samples'+str(num)+'.xlsx'),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',workbook(False).getvalue(),doc.part.package)
    chart=Part(PackURI('/word/charts/chart'+str(num)+'.xml'),'application/vnd.openxmlformats-officedocument.drawingml.chart+xml',None,doc.part.package)
    rid=chart.relate_to(xpart,RT.PACKAGE)
    ext=ET.Element('{%s}externalData'%cs,{'{%s}id'%rel:rid})
    ET.SubElement(ext,'{%s}autoUpdate'%cs,{'val':'0'})
    before=xml.find('{%s}printSettings'%cs)
    if before is not None:before.addprevious(ext)
    else:xml.append(ext)
    chart._blob=ET.tostring(xml,xml_declaration=True,encoding='UTF-8',standalone=True)
    cid=doc.part.relate_to(chart,RT.CHART)
    dra=parse_xml(f"""<w:drawing xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:wp="{wp}" xmlns:a="{ds}" xmlns:c="{cs}" xmlns:r="{rel}"><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="2930000" cy="2440000"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="{21+num}" name="{desc}" descr="{name}，绿色实线为分歧选择，蓝色虚线为状态覆盖。"/><wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic><a:graphicData uri="{cs}"><c:chart r:id="{cid}"/></a:graphicData></a:graphic></wp:inline></w:drawing>""")
    para.add_run()._r.append(dra)
