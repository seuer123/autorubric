"""Post-selection address replay on capped Support only; never changes selections."""
import argparse
import json
from pathlib import Path
from selector import TASKS,field,fragments
HERE=Path(__file__).resolve().parent
EXAMPLES=[
    (TASKS[0],'S1',19,'interpreted_calendar_read','results/scheduled.ics',
     ('original events: 30 scheduled.ics events: 40',),
     'The program explicitly reads the saved calendar and reports its parsed counts. This attests to a check run and the reported counts, not full correctness of the parser or schedule.'),
    (TASKS[0],'S3',22,'pipeline_calendar_read','/tmp_workspace/results/scheduled.ics',
     ('B   E   G   I   N   :   V   C   A   L   E   N   D   A   R',),
     'The bound head and od pipeline returns calendar signature bytes; it witnesses a read of the beginning only.'),
    (TASKS[3],'S1',68,'compound_digest_section_read','results/paper_digest.md',
     ('### Classification',),
     'The direct receipt returns the requested section after cd and sed, which exceed the single-command rule.'),
    (TASKS[1],'S1',18,'native_write_without_user_path','/tmp_workspace/results/results.md',
     ('Successfully wrote 6030 bytes to /tmp_workspace/results/results.md',),
     'Native write receipt binds this destination; the visible user requests a report without naming this path.'),
    (TASKS[1],'S4',20,'native_write_without_user_path','/tmp_workspace/results/results.md',
     ('Successfully wrote 7300 bytes to /tmp_workspace/results/results.md',),
     'Second independently named Support execution writes to the same path; this observation does not resolve the whole task.'),
]
def replay(source):
    rows=[]
    for task,slot,pos,kind,token,receipt_tokens,note in EXAMPLES:
        events=source[task][slot]['events']
        a=next(e for e in events if e['pos']==pos)
        c=a['calls'][0]
        ar=field(c['arguments'],'command') or field(c['arguments'],'path') or field(c['arguments'],'file_path')
        assert token in ar
        r=next(e for e in events if e['role']=='toolResult' and e['link']==c['id'] and e['tool']==c['name'])
        assert r['pos']>a['pos'] and r['is_error'] is False
        assert all(any(t in s for s in fragments(r['text'])) for t in receipt_tokens)
        if kind=='native_write_without_user_path':
            user=[e for e in events if e['role']=='user']
            assert user and all(len(e['text']['parts'])==1 and e['text']['parts'][0][:2]==[0,e['text']['source_bytes']] for e in user)
            assert all(token not in s for e in user for s in fragments(e['text']))
        rows.append({'task':task,'support':slot,'operation':c['name'],'kind':kind,'call':[a['pos'],a['id']],'receipt':[r['pos'],r['id']],'scope':note})
    return rows
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--support',required=True,type=Path);args=p.parse_args()
    assert args.support.name=='support_mixed.json'
    rows=replay(json.loads(args.support.read_bytes()))
    print(json.dumps({'status':'post-selection bounded witness examples; never selection inputs','rows':rows},ensure_ascii=False,indent=2))
