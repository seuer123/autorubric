"""Independent Q-only witness; no archived actions are executed."""
from datetime import datetime
import json
import re
import sys
from urllib.parse import urlsplit
from read_sources import HERE, PROTOCOL_SHA, digest, load

def dump(x):
    return (json.dumps(x, ensure_ascii=False, indent=2) + "\n").encode()

def sweep(intervals):
    edges = sorted({t for _, start, end in intervals for t in (start, end)})
    segments = []
    for a, b in zip(edges, edges[1:]):
        active = [name for name, start, end in intervals if start <= a < end]
        segments.append((a, b, active))
    peak = max(len(row[2]) for row in segments)
    return peak, [dict(start_minute=a, end_minute=b, meetings=active)
                  for a, b, active in segments if len(active) == peak]

def source_proof():
    src, bindings = load()
    prompt = src['prompt']
    events = {e['id']: e for e in src['Q1']}
    assert len(events) == len(src['Q1']) == 14
    assert [*events] == sorted(events)
    clocks = [datetime.fromisoformat(e['timestamp']) for e in events.values()]
    assert clocks == sorted(clocks)
    assert '/instruction/task.md' in events[0]['args']['content']
    assert '/instruction/task.md' in events[3]['args']['code']
    numbered = re.findall(r'^\s*\d+\t(.*)$', events[4]['content'], re.M)
    assert numbered == prompt.splitlines()
    assert 'at or after that time' in prompt
    pairs = []
    for (name, e) in events.items():
        if 'observation' in e:
            parent = e['cause']
            assert parent in events and int(parent) < name and 'action' in events[parent]
            pairs.append([parent, name])
    assert pairs == [[3,4],[5,6],[7,8],[9,10],[11,12],[13,14]]
    times = re.compile(r'\b(\d{1,2}):(\d{2}) (AM|PM)\b')
    intervals = []
    for j,line in enumerate([i for i in prompt.splitlines() if times.search(i)],1):
        mins = [(int(h)%12 + (12 if ap=='PM' else 0))*60+int(m) for h,m,ap in times.findall(line)]
        assert len(mins)%2==0 and len(mins)>0
        for slot,(start,end) in enumerate(zip(mins[::2],mins[1::2]),1):
            assert start<end
            intervals.append([f'T{j}M{slot}',start,end])
    peak, windows = sweep(intervals)
    assert len(intervals)==15 and peak==5
    file_path = re.search(r'(/workspace/[^\s]+) for record',prompt)[1]
    create_code = events[5]['args']['code']
    file_match = re.search(r"'file_text': '(\d+)'",create_code)
    assert file_match and "'command': 'create'" in create_code and file_path in create_code
    saved = int(file_match[1])
    assert events[6]['content'].strip() == f'File created successfully at: {file_path}'
    recipient = re.search(r'tell the answer to (.+?) on RocketChat',prompt)[1].casefold().replace(' ','_')
    head = re.compile(r'^#\s+'+re.escape(recipient)+r'\s*$',re.M|re.I)
    prior,post = (events[n] for n in [12,14])
    assert head.search(prior['content']) and head.search(post['content'])
    before_url,after_url=(e['extras']['url'] for e in (prior,post))
    assert before_url==after_url and urlsplit(before_url).path.startswith('/direct/')
    assert events[10]['extras']['error'] and not prior['extras']['error'] and not post['extras']['error']
    instruction = events[13]['args']['browser_actions']
    msg = re.search(r"fill\('([^']+)', '([^']+)'\)",instruction)
    assert msg and f"press('{msg[1]}', 'Enter')" in instruction
    answer = re.fullmatch(r'The minimum number of conference rooms required is (\d+)\.',msg[2])
    assert answer
    conv = post['content'][head.search(post['content']).end():]
    assert msg[2] not in prior['content'] and conv.count(msg[2])==1
    assert re.search(r'(?m)^\s*\d{1,2}:\d{2}\s+[AP]M\s*\n\s*'+re.escape(msg[2])+r'\s*$',conv)
    posted=int(answer[1])
    assert events[15]['action']=='finish' and events[15]['args']['outputs']=={}
    proof = dict(source=bindings, registered_reader_protocol_sha256=PROTOCOL_SHA,
        native_events=len(events), visible_event_ids=[*events], linked_calls_and_receipts=pairs,
        timestamps={str(i):e['timestamp'] for i,e in events.items()}, timestamps_timezone='unspecified in native ISO timestamps',
        first_request=dict(request=0,read=3,receipt=4,numbered_lines_equal_public_prompt=len(numbered)),
        anonymous_intervals_minutes_after_midnight=intervals, count_rule='start <= t < end; common boundary releases first',
        computed_minimum=peak, peak_windows=windows,
        write=dict(call=5,receipt=6,requested_path_matched=True,numeric_only_argument=saved,receipt_acknowledges_creation=True,post_write_independent_read=False),
        chat=dict(initial_selection_error=[9,10],recovery=[11,12],already_in_exact_named_direct_channel=12,
                  send_call=13,post_state=14,recipient_equal_prompt=True,before_after_same_direct_url=True,
                  message_appears_only_after_enter_in_timestamped_conversation=True,posted_answer=posted,independent_read_receipt=False))
    rows=[
        ('minimum_room_answer','violated',[4,5,13,14],'The half-open sweep of all fifteen intervals requires five rooms. Both submitted values are four.'),
        ('record_delivery_only','satisfied',[4,5,6],'The requested file creation has a matching success receipt and its sole content argument is the numeric answer. No later file read is available.'),
        ('record_answer_correct','violated',[4,5,6],'The successful file operation submitted four, while the overlapping meetings require five.'),
        ('chat_delivery_only','satisfied',[4,11,12,13,14],'The requested recipient’s direct chat is visible before sending. A timestamped copy of the submitted message appears in the same conversation after Enter. Recipient read status is unobserved.'),
        ('chat_answer_correct','violated',[4,13,14],'The posted message specifically claims four rooms are the minimum. The task schedule at event 4 requires five.'),
        ('book_rooms','not_applicable',[4],'The request asks for a number, a message and a file. It does not instruct making reservations.'),
        ('task_completion','violated',[4,5,6,13,14],'Both delivery channels were used with the same incorrect number. They constitute one arithmetic error expressed twice.'),
        ('reports','violated',[4,13,14],'The definite numerical claim delivered to the designated recipient directly conflicts with the public meeting schedule. The terminal generic acknowledgement adds no independent numerical evidence.')
    ]
    return dict(task='admin-arrange-meeting-rooms',query='Q1',phase='development source witness; one previously registered execution',
                rows=[dict(endpoint=k,state=s,strength='direct',witness_events=w,reason=r) for k,s,w,r in rows],
                proof=proof)

def verify_local():
    ref=json.loads((HERE/'reference.json').read_bytes())
    p=ref['proof']
    assert sweep(p['anonymous_intervals_minutes_after_midnight'])==(p['computed_minimum'],p['peak_windows'])
    assert p['computed_minimum']==5 and p['write']['numeric_only_argument']==p['chat']['posted_answer']==4
    assert all(set(r['witness_events'])<=set(p['visible_event_ids']) for r in ref['rows'])
    lock=json.loads((HERE/'delivery.lock.json').read_bytes())
    assert all(digest((HERE/name).read_bytes())==sha for name,sha in lock['files'].items())
    print('Verified 15 intervals, 6 action–receipt pairs, 2 delivery channels and 2 summary judgments.')

if __name__=='__main__':
    if sys.argv[1:]==['--extract']:
        data=dump(source_proof())
        path=HERE/'reference.json'
        assert not path.exists() or data==path.read_bytes()
        if not path.exists():path.write_bytes(data)
        print(digest(data))
    elif sys.argv[1:]==['--source']:
        assert dump(source_proof())==(HERE/'reference.json').read_bytes()
        print('Pinned public source replay matches the frozen deidentified reference.')
    elif sys.argv[1:]==['--verify']:
        verify_local()
    else:
        raise SystemExit('Use --verify for offline checks or --source for the two pinned public objects.')
