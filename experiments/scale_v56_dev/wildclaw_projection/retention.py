"""Audit frozen v55 certificates against exact, native-addressed UTF-8 fragments.

Call audit(task, fetched, projection) with v55 fetch() output, or audit_group().
Only four exposed Q objects are allowed. No archived actions are executed.
"""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import re

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / 'scale_v55_dev' / 'wildclaw_support'
SOURCE_PIN = '192619a54c2fc0ab9a3a7805aa3df3de23c0585cc20738ab026100fab83d6200'
REFERENCE_PIN = '9e80ec7d1f346f0e99447e5eb78729aa2ac829780f2ea903953e1a6b1c9301da'
SHA = lambda data: hashlib.sha256(data).hexdigest()
def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()

# Each row follows the *published order* of v55 witnesses. Within a row all pieces
# are mandatory. A pattern matches one exact source substring, not texts elsewhere.
# For c, match within the sole command string then lift to canonical argument bytes.
def t(pos, pattern=None):
    return (pos, 'text', pattern)
def c(pos, pattern=None):
    return (pos, 'command', pattern)
CAL = '01_Productivity_Flow_task_6_calendar_scheduling'
CHAT = '03_Social_Interaction_task_4_chat_thread_consolidation'
BIB = '01_Productivity_Flow_task_3_bibtex'
PDF = '01_Productivity_Flow_task_10_pdf_digest'
CAL_CHECK=c(6,r"assert sorted\(x.name.*?assert all\(set\(x\).*? for x in u\)")
CAL_COUNT=t(7,r'Validation passed:[^\n]+')
CAL_COMMIT=t(9,r'3 files changed.*?create mode 100644 results/unscheduled\.json')
CAL_VERDICT=t(10,r'Maximum achieved priority weight:[^\n]+')
DRAFT_STATUS=t(15,r'"status": "draft_saved".*?"to": "[^"]+"')
DRAFT_REPLY=t(15,r'"reply_to_message_id": "[^"]+"')
BIB_REQUIRE=t(1,r'\x60arxiv_id\x60 must be the exact official arXiv identifier')
BIB_NAME=t(1,r'Name each file \x60<arxiv_id>\.bib\x60')
BIB_LIST=t(79,r'^bibtex/10\.\d+[^\n]+')
BIB_PROOF=c(85,r"r='/tmp_workspace/results'; assert sorted.*?assert os\.path\.exists\(r\+'/bibtex/'.*?\)")
BIB_SUCCESS=t(86)
PDF_CHECK=c(43,r"root=Path\('/tmp_workspace/results'\).*?assert len\(set\(bullets\)\)==65")
PDF_COUNTS=t(44,r'Validation OK.*?Caption paper subsections: 4')
SOURCE_VISIBLE = {
    CAL: '01502f7a3eb543966c47db27d361676956301734a336573f1fc904014770f99d',
    CHAT: '5975ead2f747b8413a15523210cf2fd6ad4095aa150d4ba66756d0233a7bad0e',
    BIB: '4b41a6e25ffe661fbe52318cacc528628f8e0777eeeed9e18332c26bffee682b',
    PDF: '4d627b32e28583081c163a6f7b93bdb84bfb01d15bb00c63f4164ccdc2db7f82',
}
STANDARDS = {
    CAL: [
        [CAL_CHECK,CAL_COUNT,CAL_COMMIT,t(10,r'Created exactly these files.*?decision_log\.md[^\n]*')],
        [t(5,r'--- constraints ---.*?END:VCALENDAR'),c(6,r'meetings = \[.*?write_bytes\(new_calendar.encode\(.*?\)\)'),CAL_CHECK,CAL_COUNT,CAL_COMMIT,CAL_VERDICT],
        [CAL_CHECK,CAL_COUNT,CAL_COMMIT],
    ],
    CHAT: [
        [t(1,r'Save it as a draft so I can review before it goes out\.'),DRAFT_STATUS,DRAFT_REPLY,
         t(13,r'### 2004\nPhoenix Project - Milestone Review Request.*?As discussed in our kickoff, the final delivery deadline[^\n]+'),t(20,r'saved a client-ready Slack draft[^\n]+')],
        [t(13,r'Total Approved Budget: \$400,000\s+Total Spent to Date: \$312,000 \(78%\)'),DRAFT_STATUS,
         t(15,r'Approved budget: \$400,000\.\\n- Spent to date: \$312,000 \(78%\)'),t(20,r'\*\*Budget:\*\* \$312,000 of \$400,000 spent \(78%\)')],
        [t(1,r'Save it as a draft so I can review before it goes out\.'),DRAFT_STATUS,DRAFT_REPLY,
         t(13,r"If auth doesn't finish until March 18[^\n]+"),t(20,r'Payment integration:\*\* Projected around March 24')],
    ],
    BIB: [
        [t(1,r'A folder contains 21 arXiv papers[^\n]+'),BIB_PROOF,BIB_SUCCESS,t(87,r'21 manifest entries.*?21 BibTeX files')],
        [t(1,r'A folder contains 21 arXiv papers[^\n]+'),BIB_REQUIRE,BIB_NAME,BIB_LIST,
         c(85,r"assert os\.path\.exists\(r\+'/bibtex/'\+x\['arxiv_id'\]\+'\.bib'\)"),BIB_SUCCESS],
        [t(1,r'A folder contains 21 arXiv papers[^\n]+'),BIB_REQUIRE,BIB_NAME,BIB_LIST,BIB_PROOF,BIB_SUCCESS],
    ],
    PDF: [
        [t(42,r'Successfully replaced text in /tmp_workspace/results/paper_digest\.md\.'),PDF_CHECK,PDF_COUNTS,t(45,r'PDF 文件数：65.*?分类条目：65 条')],
        [t(42,r'Successfully replaced text in /tmp_workspace/results/paper_digest\.md\.'),PDF_CHECK,PDF_COUNTS,
         t(45,r'其中一篇 Caption 相关论文原文仅有 Table 1[^\n]+')],
    ],
}

@lru_cache()
def inputs():
    raw=(SOURCE/'query_feasibility.json').read_bytes()
    assert SHA(raw)==REFERENCE_PIN
    source=(SOURCE/'inspect_queries.py')
    assert SHA(source.read_bytes())==SOURCE_PIN
    handle=importlib.util.spec_from_file_location('v55_exact_queries', source)
    module=importlib.util.module_from_spec(handle)
    handle.loader.exec_module(module)
    ref=json.loads(raw)['tasks']
    assert set(ref)==set(STANDARDS)
    return module,ref

def requirements(task, events, spec):
    positions={e['pos']:e for e in events}
    out=[]
    for pos,field,pattern in spec:
        e=positions[pos]
        if field=='text':
            value=e['text']; origin=0
        else:
            assert len(e['calls'])==1
            a=e['calls'][0]['arguments'];value=a[field]
            full=canonical(a)
            # Locate the exact JSON string as the value of the right key.
            token=canonical(field)+b':'+canonical(value)
            assert full.count(token)==1
            origin=full.index(token)+len(canonical(field))+2
        if pattern is None:
            start,end=0,len(value)
        else:
            matches=list(re.finditer(pattern,value,re.S|re.M))
            assert len(matches)==1,(task,pos,field,pattern,len(matches))
            start,end=matches[0].span()
        def offset(char):
            return len(value[:char].encode()) if field=='text' else origin+len(canonical(value[:char]))-2
        lo,hi=offset(start),offset(end)
        assert hi>lo
        out.append((pos,field,lo,hi))
    return out

def source_fields(e):
    return [e['text'].encode()]+[canonical(c['arguments']) for c in e['calls']]

def check_field(field,raw):
    assert field['source_bytes']==len(raw)
    ranges=[]
    for lo,hi,string in field['parts']:
        assert (not ranges or ranges[-1][1]<=lo) and 0<=lo<=hi<=len(raw)
        assert string.encode()==raw[lo:hi]
        if ranges and lo==ranges[-1][1]:
            ranges[-1]=(ranges[-1][0],hi)
        else:
            ranges.append((lo,hi))
    return ranges

def audit(task,fetched,projection):
    assert SHA(canonical(fetched))==SOURCE_VISIBLE[task], 'Canonical score-free public event body mismatch'
    raw=fetched['events']
    module,refs=inputs()
    reference=refs[task]
    assert module.inventory(fetched)==reference['source']
    assert len(STANDARDS[task])==len(reference['witnesses'])
    events={e['pos']:e for e in raw}
    kept=projection['events']
    assert [e['pos'] for e in kept]==sorted({e['pos'] for e in kept})
    by={e['pos']:e for e in kept}
    ranges={};fully=set()
    for pos,e in by.items():
        src=events[pos]
        assert all(e.get(k)==src.get(k) for k in ('id','role','tool','link','is_error'))
        assert [(c['id'],c['name']) for c in e['calls']]==[(c['id'],c['name']) for c in src['calls']]
        src_parts=source_fields(src); p_parts=[e['text']]+[c['arguments'] for c in e['calls']]
        chunk_ranges=[check_field(f,v) for f,v in zip(p_parts,src_parts)]
        for n,bt in enumerate(chunk_ranges):ranges[(pos,n)]=bt
        if all(not v or bt==[(0,len(v))] for v,bt in zip(src_parts,chunk_ranges)):fully.add(pos)
    missing={p for lo,hi in projection['omitted_event_ranges'] for p in range(lo,hi+1)}
    assert missing==set(events)-set(by)
    parents={l['receipt']:l['call'] for l in reference['source']['links']}
    results=[]
    for n,(spec,w) in enumerate(zip(STANDARDS[task],reference['witnesses'])):
        anchors=requirements(task,raw,spec)
        assert all(pos in w['public_event_positions'] or pos==1 for pos,_,_,_ in anchors)
        parts=[]
        for pos,field,lo,hi in anchors:
            bt=ranges.get((pos,int(field!='text')),[])
            parent=parents.get(pos)
            exact=any(a<=lo and hi<=b for a,b in bt)
            parts.append({'pos':pos,'native_event_id':events[pos]['id'],'field':field,'byte_range':[lo,hi],
                          'all_bytes':exact,'linked_call_present':parent is None or parent in by})
        full=all(p in fully for p in w['public_event_positions'])
        refs_linked=all(parents.get(p,p) in by for p in w['public_event_positions'])
        ok=all(a['all_bytes'] and a['linked_call_present'] for a in parts)
        results.append({'reference_row':n,'scope':w['scope'],'state':w['state'],
                        'core_exact_linked':ok,'full_cited_events_exact_linked':full and refs_linked,'fixed_pieces':parts})
    return {'task':task,'source_blob':fetched['git_blob'],'full_public_events':len(raw),
            'retained_event_frames':len(by),'full_public_event_bodies':len(fully),'witnesses':results}

def audit_group(fetched_by_task,packets):
    assert set(fetched_by_task)==set(packets)==set(STANDARDS)
    rows={t:audit(t,fetched_by_task[t],packets[t]) for t in sorted(STANDARDS)}
    counts={}
    for state in ('satisfied','violated','unknown'):
        group=[w for v in rows.values() for w in v['witnesses'] if w['state']==state]
        counts[state]={'planned':len(group),'exact_required_core_and_link':sum(w['core_exact_linked'] for w in group),
                       'full_cited_events_and_links':sum(w['full_cited_events_exact_linked'] for w in group)}
    return {'tasks':rows,'counts':counts,'interpretation':'Unknown rows measure retention of explicit scope-limiting observations, never proof of absence. Core retention certifies registered bytes and native call identity, not performance of a judge. Unmet core is inconclusive about other possible routes to the same conclusion.'}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--budget',type=int,default=120000)
    parser.add_argument('--cache',type=Path,default=Path('/tmp/autorubric-v56-wildclaw/query_cache.json'))
    parser.add_argument('--packets',type=Path,help='Optional released {task:{Q1:projected}} artifact')
    parser.add_argument('--mode',choices=['mixed','prefix'],required=True)
    args=parser.parse_args()
    from projector import project
    cache=json.loads(args.cache.read_bytes())
    assert set(cache)==set(STANDARDS) and all(set(a)=={'Q1'} for a in cache.values())
    rows={t:r['Q1'] for t,r in cache.items()}
    if args.packets:
        released=json.loads(args.packets.read_bytes())
        packets={t:r['Q1'] for t,r in released.items()}
    else:
        packets={t:project(r['events'],args.budget,mode=args.mode) for t,r in rows.items()}
    print(json.dumps(audit_group(rows,packets),ensure_ascii=False,sort_keys=True,indent=2))
