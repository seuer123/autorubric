"""In-memory diagnostic display for native action, receipt and communicated output only."""
import re

def clean(s):
    s=re.sub(r'(?i)https?://[^\s"\'\)]+','[uri]',s)
    s=re.sub(r'(?i)(?:authorization|password|passwd|cookie|token|login|secret|api.key).{0,90}', '[private field]',s)
    s=re.sub(r'\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b','[mail]',s,flags=re.I)
    s=re.sub(r'\b[A-Za-z0-9+/=]{45,}\b','[long value]',s)
    return s

def actions(q):
    for e in q:
        if 'action' not in e or e.get('source')!='agent':continue
        a=e.get('args',{})
        print(e['id'],e['action'],clean(str(a.get('code') or a.get('command') or a.get('browser_actions') or a.get('content') or a.get('outputs') or e.get('message','')))[:240].replace('\n',' | '))

def receipts(q,ids=None):
    for e in q:
        if 'observation' not in e or (ids is not None and e['id'] not in ids):continue
        if e['id']==4:continue
        s=clean(str(e.get('content','')))
        if e['observation']=='browse':
            print(e['id'], 'browser', e.get('extras',{}).get('error'),len(s),s[-300:].replace('\n',' | '))
        else:print(e['id'],len(s),s[:1050].replace('\n',' | '))
