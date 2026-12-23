import re
import xml.etree.ElementTree as ET
def parse(x):
    return ET.fromstring('<doc>'+x+'</doc>')
def flat(e):
    return re.sub(r'\s+','',''.join(e.itertext()))
