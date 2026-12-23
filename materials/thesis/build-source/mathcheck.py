from pathlib import Path
from zipfile import ZipFile
from lxml import etree as ET
import json,subprocess,sys
from shutil import which
run=which('pandoc') or 'pandoc'
parts=json.loads(Path((sys.argv[1] if len(sys.argv)>1 else 'excerpt')+'-formulas.json').read_text())
md='\n\n'.join('$$'+e[0]+'$$' for e in parts)
subprocess.run([str(run),'-f','markdown','-t','docx','-o','math.docx'],input=md,check=True,text=True)
root=ET.fromstring(ZipFile('math.docx').read('word/document.xml'))
nm={'m':'http://schemas.openxmlformats.org/officeDocument/2006/math'}
z=root.xpath('.//m:oMath',namespaces=nm)
assert len(z)==len(parts)
for (f,k),m in zip(parts,z):print(k,''.join(m.xpath('.//m:t/text()',namespaces=nm)))
