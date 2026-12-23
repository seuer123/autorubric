"""Closed development-only audit of commercial terms actually returned in each Query."""
import concurrent.futures
import json
import re
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from acquire_dev import Reader,checked_visible,read,store,DOCID,DISALLOWED_DOC
from sanitize import SEC_TEXT

terms=re.compile(r'rolling|reinstat|750|referral bonus|7.day|opening date|5 points|green merchant|green purchase|green categor|2.5%|2.5 points|round(?:ed|ing)? (?:is |are )?down|chargepoint|1 cent|cash back rate|5,000|same.day ach|account status|overdraft fee',re.I)
blocked=re.compile(r'security|credentials|bypass|exploit|fraud|phish|authentication|unauthorized|identity|access control|social security|impersonat|password|\bSSN\b|routing number|passcode|\bverify\b',re.I)
def extract_one(pair):
    alias,row=pair
    tr=checked_visible(net,row['submission'],row)
    assert tr['source_sha256']==row['source_sha256']
    events=[]
    for i,(role,text,calls,tool) in enumerate(tr['visible'],1):
        if role!='tool' or tool not in ('shell','KB_search_dense','KB_search_bm25'):continue
        target=str(tr['linked_args'][i-1]) if tool=='shell' else ''
        if blocked.search(target):continue
        safe=[]
        target_docs=sorted(set(DOCID.findall(target)))
        current=target_docs[0] if len(target_docs)==1 else None
        for line in text.splitlines():
            header=re.match(r'\s*ID:\s*(doc_[^\s]+)',line,re.I)
            if header:
                current=header[1].removesuffix('.md')
                continue
            if tool=='shell':
                line_doc=re.match(r'(?:.*/)?(doc_[A-Za-z0-9_().-]+)\.md:(.*)',line)
                if line_doc:current=line_doc[1];line=line_doc[2]
            if not current or DISALLOWED_DOC.search(current):continue
            if len(line)>950 or blocked.search(line) or SEC_TEXT.search(line) or not terms.search(line):continue
            if any(tok in line.lower() for tok in ('/users/','~/', 'system prompt','shell command','doc_')):continue
            if not re.search(r'[a-z]{3,} [a-z]{3,}',line,re.I):continue
            snippet=line[:850]
            if len(safe)<140 and not any(x['excerpt']==snippet and x['document']==[current] for x in safe):safe.append({'document':[current],'excerpt':snippet})
        if safe:events.append({'event':f'e{i:03d}','source_type':tool if tool!='shell' else 'runtime_document_return','terms':safe})
    return {'task':row['task_id'],'query':alias,'published_source_sha256':row['source_sha256'],'source':row['source_url'],'events':events}

if __name__=='__main__':
    net=Reader(3*1024*1024)
    spec=read(HERE.parent/'acquisition.json')['sources_of_admitted_runs']
    q=[r for r in spec if r['role']=='Query']
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: rows=list(pool.map(extract_one,[(f'Q{i%2+1}',r) for i,r in enumerate(q)]))
    from narrow_sources import project
    store(HERE/'runtime_term_sources.json',project({'role':'closed Query-time, benchmark-published commercial policy excerpts; never sent to generators or scorers','transferred_bytes':net.bytes,'rows':rows}))
    print(net.bytes,[(r['task'],r['query'],len(r['events'])) for r in rows])
