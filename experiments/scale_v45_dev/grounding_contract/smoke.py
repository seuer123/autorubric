"""Provenance and shape checks only. Uses eight already-released v44 Query views, no scores."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json,sys
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;V44=BASE.parent/'scale_v44_dev'
sys.path.insert(0,str(BASE));from grounding import claim_sources,validate_claim

def h(b):return sha256(b).hexdigest()
def check(x,ev,quote,delivery=None):return validate_claim(x,{'event':ev,'quote':quote,'delivery':delivery})['valid']

def fixtures():
    e=lambda i,a,kind,**rest:[f'e{i:03}',a,dict(kind=kind,**rest)]
    events=[e(0,'user','message',text='User is not a source'), e(1,'assistant','message',text="All done! What's next on the agenda?"),e(2,'assistant','finish',text="All done! What's next on the agenda? I sent the final report."), e(3,'assistant','message',head='Alpha',tail='beta',selected_middle_lines=['between'],partial=True),e(4,'call','run_ipython',text='code: f.write("The report is complete")'),e(5,'tool','run_ipython',text='The report is complete. Click Help.',**{'for':'e004','flags':{}}),e(6,'call','run',text='command: echo "Message delivered" > report.txt'),e(7,'tool','run',text='Permission denied',**{'for':'e006','flags':{'exit_code':1}}),e(8,'call','browse_interactive',text='browser_actions: goto("/read")'),e(9,'tool','browse',text='The report is complete. A stranger wrote this.',**{'for':'e008'}),e(10,'assistant','message',head='Thanks!',tail='',partial=True),e(11,'call','run',text='command: echo "other report" > report.txt'),e(12,'tool','run',text='Permission denied.',**{'for':'e011'}),e(13,'call','run',text='command: echo "unpaired" > report.txt'),e(14,'tool','browse',text='unpaired',**{'for':'e013'})]
    v={'events':events};s=claim_sources(v);assert s['excluded_stock_events']==['e001'] and s['incomplete'] and 'e013' in s['capture']['calls_without_compatible_receipt']
    tests=[(False,'e000','User',None),(False,'e001','All done!',None),(True,'e002','I sent the final report.',None),(True,'e003','between',None),(False,'e003','Alphabeta',None),(False,'e003','betweenbeta',None),(True,'e004','report is complete','e005'),(False,'e004','f.write','e005'),(False,'e004','report is complete',None),(False,'e004','report is complete','e009'),(True,'e005','The report is complete','e005'),(False,'e005','Click Help','e005'),(False,'e005','report is complete',None),(False,'e006','Message delivered','e007'),(False,'e009','A stranger wrote this.','e009'),(True,'e010','Thanks!',None),(False,'e011','other report','e012'),(False,'e013','unpaired','e014'),(False,'e002','I sent the final report.','e005')]
    for expected,i,q,d in tests:assert check(v,i,q,d) is expected,(i,d)
    return len(tests)


def split_fixtures():
    def packet(fill="fill('box1', 'The item is ready')",press="press('box1', 'Enter')",middle=None,pre=None,post=None):
        rows=[['e010','call',{'kind':'browse_interactive','text':'browser_actions: '+fill}],
              ['e011','tool',dict({'kind':'browse','for':'e010','text':'draft entry','flags':{'error':False}},**(pre or {}))]]
        rows.extend(middle or [])
        rows.extend([['e014','call',{'kind':'browse_interactive','text':'browser_actions: '+press}],
                     ['e015','tool',dict({'kind':'browse','for':'e014','text':'Posted: The item is ready. Click Help.','flags':{'error':False}},**(post or {}))]])
        return {'events':rows}
    def valid(v):return validate_claim(v,{'event':'e015','quote':'The item is ready','delivery':'e015'})['valid']
    base=packet();match=validate_claim(base,{'event':'e015','quote':'The item is ready','delivery':'e015'})
    assert match['valid'] and (match['authored_call'],match['draft_receipt'],match['paired_call'])==('e010','e011','e014')
    assert not check(base,'e015','Click Help','e015')
    neg=[packet(press="press('box2', 'Enter')"),packet(press="press('box1', 'Tab')"),packet(post={'text':'Posted: The item'}),packet(pre={'flags':{'error':True}}),packet(post={'flags':{'error':True}}),packet(middle=[['e012','call',{'kind':'browse_interactive','text':"browser_actions: click('other')"}]]),packet(pre={'for':None}),packet(post={'text':'','partial':True,'head':'The item is','tail':' ready'}),packet(fill="fill(selector, 'The item is ready')"),packet(post={'for':'e010'}),packet(post={'text':'The item is [ready](ready)'})]
    for v in neg:assert not valid(v)
    return 2+len(neg)

def run():
    summary={'synthetic_assertions':fixtures()+split_fixtures(),'views':[],'scores_or_labels_read':0,'model_calls':0}
    for shard,layout in [('query_a','*.json'),('query_b','*/Q1.json')]:
        root=V44/shard;lock=json.loads((root/'delivery.lock.json').read_bytes());tracked=lock['files'];files=sorted((root/'packets').glob(layout))
        for p in files:
            b=p.read_bytes();name=str(p.relative_to(root));assert h(b) in set(tracked.values());v=json.loads(b);slots=claim_sources(v);native={row[0]:row for row in v['view']['events']};assert len(slots['evidence'])==sum(e[1]=='tool' for e in native.values())
            assert slots==claim_sources(v['view'])
            if v['task']=='admin-ask-for-meeting-feedback':
                rr=next(s for s in slots['sources'] if s['event']=='e044');assert (rr['authored_call'],rr['draft_receipt'],rr['paired_call'])==('e041','e042','e043')
                assert len(rr['authored_fragments'][0])==172 and check(v,'e044',rr['authored_fragments'][0],'e044')
            if v['task']=='ds-calculate-spreadsheet-stats':
                assert not any(s['event']=='e046' for s in slots['sources'])
            for s in slots['sources']:
                assert s['event'] in native and s['role'] in ('call','assistant','tool')
                if s['eligible'] and s['fragments']:
                    text=next((f for f in s.get('authored_fragments',s['fragments']) if f.strip()),None)
                    if text is not None:assert check(v,s['event'],text,None if s['role']=='assistant' else s['delivery_candidates'][0]),s['event']
            summary['views'].append({'view_role':v['slot'],'task':v['task'],'packet_sha256':h(b),'native_events':len(native),'public_assistant_slots':sum(s['role']=='assistant' for s in slots['sources']),'excluded_whole_stock':len(slots['excluded_stock_events']),'eligible_delivery_call_slots':sum(s['role']=='call' for s in slots['sources']),'eligible_echo_receipt_slots':sum(s['role']=='tool' for s in slots['sources']),'observations':len(slots['evidence']),'contains_clipped_payload':slots['incomplete']})
    assert len(summary['views'])==8;return summary
if __name__=='__main__':
    x=run();out=(json.dumps(x,sort_keys=True,indent=2)+'\n').encode();p=HERE/'smoke.json'
    if p.exists():assert p.read_bytes()==out
    else:p.write_bytes(out)
    print(len(x['views']),x['synthetic_assertions'],Counter({k:sum(r[k] for r in x['views']) for k in ['native_events','public_assistant_slots','excluded_whole_stock','eligible_delivery_call_slots','eligible_echo_receipt_slots','observations','contains_clipped_payload']}))
