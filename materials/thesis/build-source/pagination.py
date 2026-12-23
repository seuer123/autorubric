import json,re
import xml.etree.ElementTree as ET
from pypdf import PdfReader
from pathlib import Path
root=ET.fromstring('<doc>'+Path('thesis.xml').read_text()+'</doc>')
t=[''.join(e.itertext()) for e in root if e.tag in ('h1','h2')][2:]
doc=PdfReader(next(Path('render').glob('*.pdf')))
def flat(x):return re.sub(r'\s+','',x)
pages={}
for i,p in enumerate(doc.pages,1):
 text=flat(p.extract_text())
 for h in t:
  if flat(h) in text and i>4:pages[h]=i
 print(i,len(text),text[:18],text[-19:])
print('bookmarks',list(pages.values()))
if len(pages)==len(t):Path('indices.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2))
