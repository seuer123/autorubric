from lxml import etree as ET
from zipfile import ZipFile
from pathlib import Path
from io import BytesIO
import openpyxl,pypdf,json,re,posixpath,hashlib
d=Path('rebuilt/AutoRubric.docx')
doc=ZipFile(d)
assert doc.testzip() is None
ns={'m':'http://schemas.openxmlformats.org/officeDocument/2006/math','w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main','c':'http://schemas.openxmlformats.org/drawingml/2006/chart','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
def xp(x,pat):return x.xpath(pat,namespaces=ns)
def attr(x,abbr):pref,n=abbr.split(':');return x.get('{'+ns[pref]+'}'+n)
def normalize(s):return re.sub(r'[\s\u2060]','',s)
def flat(x):return normalize(''.join(x.itertext()))
def txt(x):return normalize(''.join(xp(x,'.//w:t/text()')))
orig=ET.fromstring('<doc>'+Path('thesis.xml').read_text()+'</doc>')
a=ET.fromstring(doc.read('word/document.xml'))
def relations(filename):return {k.get('Id'):k.get('Target') for k in ET.fromstring(doc.read(filename))}
rels=relations('word/_rels/document.xml.rels')
tables=xp(a,'.//w:tbl')
assert len(tables)==len(orig.findall('table'))
ct=0
for t,xml in zip(tables,orig.findall('table')):
 old=[[flat(c) for c in row] for row in xml.findall('.//tr')]
 new=[[txt(c) for c in xp(row,'./w:tc')] for row in xp(t,'./w:tr')]
 assert old==new, (old,new)
 ct+=sum(map(len,old))
print('identical tables and cells',len(tables),ct)
p=[txt(x) for x in xp(a,'./w:body/w:p') if txt(x) and not xp(x,'./w:pPr/w:pStyle[@w:val="Contentsentry" or @w:val="Contentsheading"]')]
q=[normalize(''.join(x.itertext()).replace(x.find('latex').text,'')) if x.find('latex') is not None else flat(x) for x in orig if x.tag not in ['table','img']]
eq=xp(a,'.//m:oMath')
math=ET.fromstring(ZipFile('math.docx').read('word/document.xml'))
other=xp(math,'.//m:oMath')
goal=json.loads(Path('thesis-formulas.json').read_text())
assert len(eq)==len(other)==len(goal)==len(orig.findall('.//latex'))
assert len(xp(a,'.//m:m'))==1
for e,f in zip(eq,other):
 assert xp(e,'.//m:t/text()')==xp(f,'.//m:t/text()')
 assert [z.tag for z in e.iter()]==[z.tag for z in f.iter()]
print('native math',len(eq))
assert p==q,(len(p),len(q),next(((x[:100],y[:100]) for x,y in zip(p,q) if x!=y),None))
print('identical paragraphs',len(q))
colors=xp(a,'.//w:r[w:rPr/w:shd]')
assert [txt(t) for t in colors]==[flat(t) for t in orig.iter('span')]
links=xp(a,'.//w:hyperlink[@r:id]')
assert [(txt(k),rels[attr(k,'r:id')]) for k in links]==[(flat(t),t.get('href')) for t in orig.iter('a')]
print('highlights and links',len(colors),len(links))
assert len(xp(a,'.//w:pStyle[@w:val="Heading1"]'))==10 and len(xp(a,'.//w:pStyle[@w:val="Heading2"]'))==len(orig.findall('h2'))
bm={attr(k,'w:name'):txt(k.getparent()) for k in xp(a,'.//w:bookmarkStart')}
toc={attr(k,'w:anchor'):txt(k) for k in xp(a,'.//w:hyperlink[@w:anchor]')}
assert bm==toc and len(toc)==8+len(orig.findall('h2'))
ind=json.loads(Path('indices.json').read_text())
assert len(ind)==len(bm)
for i,(title,num) in enumerate(ind.items()):
 z=xp(a,f'.//w:hyperlink[@w:anchor="Section{i}"]')[0]
 assert txt(z)==normalize(title)
 assert 'PAGEREF Section'+str(i) in ''.join(xp(z.getparent(),'.//w:instrText/text()'))
 assert txt(z.getparent())==normalize(title)+str(num)
pdf=pypdf.PdfReader(next(Path('.').glob('AutoRubric-*.pdf')))
assert len(pdf.pages)>=20
texts=[normalize(page.extract_text()) for page in pdf.pages]
for title,num in ind.items(): assert normalize(title) in texts[num-1]
print('TOC headings, bookmark links and actual pages', list(ind.values()))
proof=json.loads(Path('chart-data.json').read_text())
charts=xp(a,'.//c:chart')
assert len(charts)==3
for chart,dom in zip(charts,['d','h']):
 cname=posixpath.normpath('word/'+rels[attr(chart,'r:id')])
 cx=ET.fromstring(doc.read(cname))
 external=xp(cx,'./c:externalData')[0]
 cr=relations('word/charts/_rels/'+posixpath.basename(cname)+'.rels')
 emb=posixpath.normpath(posixpath.join(posixpath.dirname(cname),cr[attr(external,'r:id')]))
 assert emb.startswith('word/embeddings/')
 sheet=openpyxl.load_workbook(BytesIO(doc.read(emb)),data_only=True).active
 assert sheet.title=='Data'
 assert [sheet.cell(i,1).value for i in range(2,6)]==['2条','3条','4条','5条']
 series=xp(cx,'.//c:ser')
 assert len(series)==2
 for col,(xml,tag) in enumerate(zip(series,['D','C']),2):
  vals=[float(i) for i in xp(xml,'./c:val//c:numCache/c:pt/c:v/text()')]
  worksheet=[sheet.cell(i,col).value for i in range(2,6)]
  expected=[v/100 for v in proof[dom][tag]]
  assert len(vals)==4 and all(abs(o-w)<1e-12 and abs(o-v)<1e-12 for o,w,v in zip(expected,worksheet,vals))
  assert xp(xml,'./c:cat//c:strCache/c:pt/c:v/text()')==['2条','3条','4条','5条']
  L='BC'[col-2]
  assert xp(xml,'./c:val/c:numRef/c:f/text()')==['Data!$'+L+'$2:$'+L+'$5']
 print(dom,'matches embedded workbook and chart',emb)
cname=posixpath.normpath('word/'+rels[attr(charts[2],'r:id')])
cx=ET.fromstring(doc.read(cname));external=xp(cx,'./c:externalData')[0]
cr=relations('word/charts/_rels/'+posixpath.basename(cname)+'.rels')
emb=posixpath.normpath(posixpath.join(posixpath.dirname(cname),cr[attr(external,'r:id')]))
sheet=openpyxl.load_workbook(BytesIO(doc.read(emb)),data_only=True).active
testdata=json.loads(Path('outcome-fig.json').read_text())
assert sheet.title=='Data' and len(testdata)==8
for i,u in enumerate(testdata,2):
 assert sheet.cell(i,1).value==u['name'] and sheet.cell(i,7).value==u['n']
 assert all(abs(sheet.cell(i,j).value-u[x])<1e-10 for j,x in enumerate(('delta','lo','hi'),2))
for col,pattern in [(2,'c:val'),(5,'c:errBars/c:plus'),(6,'c:errBars/c:minus')]:
 vals=[float(y) for y in xp(cx,'.//c:ser/'+pattern+'//c:numCache/c:pt/c:v/text()')]
 assert len(vals)==8 and all(abs(v-sheet.cell(i,col).value)<1e-9 for i,v in enumerate(vals,2)),vals
print('confirmed embedded paired chart, endpoints, and both custom error series')
sourcefiles=[Path(x.get('path').replace('@./','')) for x in orig.findall('img') if not any(s in x.get('path') for s in ['budgets','intervals'])]
images=[x for x in doc.namelist() if x.startswith('word/media/')]
assert len(images)==len(sourcefiles)
assert sorted([hashlib.sha256(x.read_bytes()).hexdigest() for x in sourcefiles])==sorted([hashlib.sha256(doc.read(x)).hexdigest() for x in images])
print('source images identical',len(images))
print('verified',len(pdf.pages),'pages',d.name,hashlib.sha256(d.read_bytes()).hexdigest())
