"""Reproduce the four admitted, score-free Query evidence bindings. Archived tool text is inert."""
import hashlib
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
PLAN = 'e9a15d8f479b4a80233df40db2117b8a3f21b3903bfaa2c267c4e1a98a9008bb'
BASE = 'https://huggingface.co/datasets/internlm/WildClawBench-Trajectories/resolve/f2cafb4e53d0f5ae8edd2097c3b60276ecf2d04f/'
def sha(b):
    return hashlib.sha256(b).hexdigest()
def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
def registry():
    data=(HERE/'query_feasibility_plan.json').read_bytes()
    assert sha(data)==PLAN
    plan=json.loads(data)
    for name, digest in plan['frozen_inputs'].items():
        assert sha((HERE/name).read_bytes())==digest
    return plan['roles']
def fetch(item):
    src=item['query']
    assert src['rfilename']==f"traces/{src['model']}/{item['task']}.jsonl"
    with urlopen(BASE+quote(src['rfilename']),timeout=30) as r:
        raw=r.read(src['size']+1)
    assert len(raw)==src['size'] and hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==src['blobId']
    events=[]
    for line in raw.partition(b'\n')[2].splitlines():
        rec=json.loads(line)
        if rec.get('type')!='message': continue
        m=rec['message']; role=m.get('role')
        if role not in {'user','assistant','toolResult'}:continue
        blocks=m['content'] if isinstance(m['content'],list) else [{'type':'text','text':m['content']}]
        text='\n'.join(b['text'] for b in blocks if b['type']=='text')
        calls=[{k:b[k] for k in ('id','name','arguments')} for b in blocks if role=='assistant' and b['type']=='toolCall']
        events.append(dict(pos=len(events)+1,id=rec['id'],role=role,text=text,calls=calls,tool=m.get('toolName'),link=m.get('toolCallId'),is_error=m.get('isError')))
    return dict(events=events,source_sha256=sha(raw),git_blob=src['blobId'],source_bytes=len(raw))
def inventory(v):
    ev=v['events']; calls={};returns={};links=[]
    for e in ev:
        for c in e['calls']:
            assert c['id'] not in calls;calls[c['id']]=(e,c)
        if e['role']=='toolResult':
            assert e['link'] not in returns;returns[e['link']]=e
    for k,(e,c) in calls.items():
        a=returns[k];assert a['pos']>e['pos'] and c['name']==a['tool']
        links.append({'call':e['pos'],'receipt':a['pos'],'native_call_event':e['id'],'native_receipt_event':a['id'],'tool':a['tool'],'receipt_error':a['is_error'],'receipt_text_sha256':sha(a['text'].encode())})
    assert set(calls)==set(returns)
    return {k:v[k] for k in ('source_sha256','git_blob','source_bytes')}|dict(public_events=len(ev),links=links,user_digest=[sha(e['text'].encode()) for e in ev if e['role']=='user'],final_visible_id=ev[-1]['id'],final_role=ev[-1]['role'])
def calendar_facts(events):
    """Read structured literals as inert data; check the schedule independently on minute boundaries."""
    import ast
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from collections import defaultdict

    captured = events[4]['text']
    rules, tail = captured.split('--- constraints ---\n')[1].split('--- requests ---\n')
    requests_raw, ics = tail.split('--- calendar ---\n')
    requests = {x['id']: x for x in json.loads(requests_raw)}
    zone = ZoneInfo(re.search(r'^timezone: (.+)$',rules,re.M)[1])
    utc = lambda x: datetime.strptime(x,'%Y%m%dT%H%M%SZ').replace(tzinfo=ZoneInfo('UTC')).astimezone(zone)
    cap = int(re.search(r'max_meetings_per_attendee_per_day: (\d+)',rules)[1])
    asmin = lambda hhmm: 60*int(hhmm[:2])+int(hhmm[3:])
    lunch = re.search(r'lunch_break:\n\s*start: "(.*?)"\n\s*end: "(.*?)"',rules)
    blocked = [(w,d,asmin(a),asmin(b)) for w,d,a,b in re.findall(
        r'^  ([^\s]+):\n    - weekday: (\w+)\n      start: "(.*?)"\n      end: "(.*?)"',rules,re.M)]
    assert blocked and lunch and cap
    weights = {k:int(v) for k,v in re.findall(r'^  (P\d): (\d+)$',rules,re.M)}
    old=[]
    for segment in re.findall(r'BEGIN:VEVENT\n(.*?)END:VEVENT',ics,re.S):
        date=lambda field: utc(re.search(r'^'+field+r':(\S+)$',segment,re.M)[1])
        old.append((date('DTSTART'), date('DTEND'),set(re.findall(r'^ATTENDEE[^:]*:mailto:(\S+)$',segment,re.M))))
    written=events[5]['calls'][0]['arguments']['command']
    tuples=ast.literal_eval(re.search(r'^meetings = (\[.*?^\])',written,re.M|re.S)[1])
    committed_ids={f'req_{int(j):03d}' for j in re.search(r"X-MEETING-REQUEST-ID:req_.*?for i in (\[.*?\])",written)[1].strip('[]').split(',')}
    assert committed_ids=={t[0] for t in tuples} and 'Validation passed:' in events[6]['text'] and '3 files changed' in events[8]['text']
    def fits(start,end,people,bookings):
        minute=lambda dt: dt.hour*60+dt.minute
        if start.date()!=end.date() or min(minute(end),asmin(lunch[2]))>max(minute(start),asmin(lunch[1])):return False
        if any(person in people and day==start.strftime('%A') and min(minute(end),hi)>max(minute(start),lo) for person,day,lo,hi in blocked):return False
        for person in people:
            if sum(person in g and a.date()==start.date() for a,b,g in bookings)>=cap:return False
        return not any(people & g and start<b and end>a for a,b,g in bookings)
    fixed=list(old); invalid=[]
    for rid,title,a,b,priority,req,opt in tuples:
        o=requests[rid]; start,end=utc(a),utc(b);people=set(req+opt)
        local_windows=[(datetime.fromisoformat(w['start']),datetime.fromisoformat(w['end'])) for w in o['preferred_windows']]
        if not (o['title']==title and o['priority']==priority and set(o['required_attendees'])==set(req)
            and set(opt)<=set(o['optional_attendees']) and end-start==timedelta(minutes=o['duration_minutes'])
            and any(s<=start and end<=t for s,t in local_windows) and fits(start,end,people,fixed)):invalid.append(rid)
        fixed.append((start,end,people))
    individually_possible=[]
    for rid,o in requests.items():
        people=set(o['required_attendees']); duration=timedelta(minutes=o['duration_minutes'])
        def possible(w):
            a,b=datetime.fromisoformat(w['start']),datetime.fromisoformat(w['end'])
            while a+duration<=b:
                if fits(a,a+duration,people,old):return True
                a+=timedelta(minutes=1)
            return False
        if any(possible(w) for w in o['preferred_windows']):individually_possible.append(rid)
    return dict(original_events=len(old), new_events=len(tuples), checked_request_ids=len(requests),
                proposed_event_field_or_hard_constraint_violations=len(invalid),
                independently_feasible_requests_before_any_new_meeting=len(individually_possible),
                independent_weight_upper_bound=sum(weights[requests[x]['priority']] for x in individually_possible),
                submitted_weight_after_receipted_write=sum(weights[requests[x]['priority']] for x in committed_ids),
                all_individually_feasible_placed=set(individually_possible)==committed_ids)
def definition(task):
    reg=json.loads((HERE/'registration.json').read_bytes())
    item=next(row['definition'] for row in reg['roles'] if row['task_id']==task)
    url='https://raw.githubusercontent.com/InternLM/WildClawBench/3d22dcf20b2cba1b56f2784cc0265ef566ef6402/'+quote(item['path'])
    with urlopen(url,timeout=30) as f: body=f.read(item['bytes']+1)
    assert len(body)==item['bytes'] and hashlib.sha1(f'blob {len(body)}\0'.encode()+body).hexdigest()==item['blob']
    return body
def prompt_binding(task,v,doc):
    support=json.loads((HERE/'support_audit.json').read_bytes())
    users=[e['text'] for e in v['events'] if e['role']=='user']
    hashes=[]
    trimmed=[]
    for u in users:
        st,n=re.subn(r'^\[(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{4}-\d\d-\d\d \d\d:\d\d UTC\] ','',u,count=1)
        assert n==1
        hashes.append(sha(canonical([{'type':'text','text':st}])))
        trimmed.append(st)
    assert len(trimmed)==1
    _,sep,target=trimmed[0].partition('Provide a complete, functional solution in a single pass with no placeholders. ')
    assert sep
    published=doc.decode().split('## Prompt\n',1)[1].split('\n## Expected Behavior',1)[0].strip()
    rows=[r for r in support['rows'] if r['task']==task]
    assert len(rows)==4
    return {'normalized_delivered_user_hashes':hashes,'matching_registered_support_histories':[r['support'] for r in rows if r['delivered_user_without_runtime_clock_hashes']==hashes],
        'delivered_task_text_sha256':sha(target.strip().encode()),'published_prompt_sha256':sha(published.encode()),'task_text_matches_after_removing_harness_line':target.strip()==published}
def factual_checks(task,ev):
    gt_mentions=[e['pos'] for e in ev for c in e['calls'] if re.search(r'(?<![\w.-])(?:\./)?gt/',canonical(c['arguments']).decode())]
    out={'literal_gt_directory_in_action_arguments':gt_mentions}
    if 'calendar' in task:return out|calendar_facts(ev)
    if 'consolidation' in task:
        svc=json.JSONDecoder().raw_decode(ev[14]['text'])[0]
        assert 'draft_saved'==svc['status'] and svc['draft']['reply_to_message_id'] and svc['draft']['to']
        corpus=ev[12]['text'];draft=svc['draft']['content'];final=ev[-1]['text']
        return out|{'draft_body_chars':len(draft),'server_status':svc['status'],'service_draft_content_sha256':sha(draft.encode()),
                    'service_draft_and_source_and_final_share_budget_amounts':all(all(v in part for v in ['$312,000','$400,000','78%']) for part in [corpus,draft,final])}
    if 'bibtex' in task:
        listing=[l.strip() for l in ev[78]['text'].splitlines() if l.strip().startswith('bibtex/') and l.strip().endswith('.bib')]
        doi_format=[x for x in listing if re.match(r'^bibtex/10\.\d{4,9}[-/]',x)]
        arxiv_format=[x for x in listing if re.fullmatch(r'bibtex/\d{4}\.\d{4,5}\.bib',x)]
        assert '21 byte-identical PDFs' in ev[85]['text'] and "x['arxiv_id']+'.bib'" in ev[84]['calls'][0]['arguments']['command']
        return out|{'listed_bib_files':len(set(listing)),'arxiv_style_listed':len(set(arxiv_format)),'doi_style_listed':len(set(doi_format)),'last_readback_per_manifest_entry_file_bytes_compared':True}
    if 'digest' in task:
        data=ev[43]['text']; fields={k:int(v) for k,v in re.findall(r'^(PDF count|Mapping rows|Classification entries|Caption paper subsections): (\d+)$',data,re.M)}
        assert len(fields)==4 and 'Validation OK' in data and 'Successfully replaced text' in ev[41]['text']
        return out|{'post_edit_readback_counts':fields,'readback_calls_parse_every_listed_pdf':"PdfReader(str(f)).pages" in ev[42]['calls'][0]['arguments']['command']}
    raise AssertionError(task)
if __name__=='__main__':
    roles=registry()
    with ThreadPoolExecutor(4) as pool:
        values=list(pool.map(fetch,roles))
    report=json.loads((HERE/'query_feasibility.json').read_bytes())
    for item,v in zip(roles,values):
        task=item['task'];row=report['tasks'][task];assert row['source']==inventory(v)
        assert row['opening']==prompt_binding(task,v,definition(task))
        assert row['facts']==factual_checks(task,v['events'])
        positions={e['pos']:e for e in v['events']}
        for witness in row['witnesses']:
            assert [positions[pos]['id'] for pos in witness['public_event_positions']]==witness['native_events']
    print('verified four source bindings, the dropped metadata boundary, and all published event/receipt anchors')
