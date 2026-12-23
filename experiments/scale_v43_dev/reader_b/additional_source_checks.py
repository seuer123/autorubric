"""Rebuild only finite public terminal/case fields needed for local source checks; scratch is removed at sealing."""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs,urlsplit
import re
import reader as r
from acquire import H,safe

def rebuild(item):
    task,v=item; doc,hh=r.one('Q1',v['allowed']['Q1'],task)
    out=[]
    for e in doc:
        if e.get('action')=='finish':
            s=e.get('message','')
            # Public top-level Event.message only. args.thought is never accessed.
            out.append({'event':e['id'],'outer_public_message_chars':len(s),'sha256':r.digest(s.encode()),'outer_message':safe(s) if len(s)<=400 else None})
    if task=='admin-mass-forms-filling':
        e=next(x for x in doc if x['id']==33)
        u=re.search(r"goto\(['\"]([^'\"]+)",e['args']['browser_actions'])[1]
        p=urlsplit(u);a=parse_qs(p.query).get('dir',[])
        r.emit(r.HERE/'forms_scope.json',{'source_sha256':hh['source_sha256'],'event':33,'is_registered_office_file_host':p.hostname=='the-agent-company.com' and p.port==8092,'directory_parameter_matches_required_Admin_directory':a==['/Documents/Admin'],'directory_parameter_matches_parent_Documents':a==['/Documents']})
    return task,out
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=3) as ex:r.emit(r.HERE/'terminal_public.json',dict(ex.map(rebuild,r.release(H).items())))
