"""Offline address- and clause-level visibility check. Uses only the three sealed Q views and old reader A."""
from pathlib import Path
import json, hashlib, re
H=Path(__file__).resolve().parent;root=H.parent
old=root.parent/'scale_v43_dev'/'reader_a'
def sha(data):return hashlib.sha256(data).hexdigest()
def read(p):return json.loads(p.read_bytes())
def tm(x):
    if 'text' in x:return x['text']
    return '\n'.join([x.get('head',''),*x.get('selected_middle_lines',[]),x.get('tail','')])
def run():
    deliveries=[(root/'query_a'/'delivery.lock.json','2150b961860dc8c4fa057e5a7b43a1426cc0d441ba30eb56104f80934bceea89'),(old/'delivery.lock.json','6a2dec91eb908c0674e5037a8078f289fe81038c936aa1a0fa3e06e16cfa2d18')]
    for p,h in deliveries: assert sha(p.read_bytes())==h
    oldref=old/'reference.json'; m=root/'query_a'/'manifest.json'
    assert read(deliveries[0][0])['files']['query_a/manifest.json']==sha(m.read_bytes())
    assert read(deliveries[1][0])['files']['reference.json']==sha(oldref.read_bytes())
    ref=read(oldref)['rows'];out=[]
    for r in read(m)['rows']:
        t=r['task'];file=root/r['packet'];assert sha(file.read_bytes())==r['packet_sha256']
        p=read(file);view={int(a[1:]):c for a,_,c in p['view']['events']}; text=lambda i:tm(view[i])
        refs=[x for x in ref if x['task']==t]; addresses=sorted(set(n for x in refs for n in x['witness_events']))
        assert set(addresses)<=set(view);clipped=[n for n in addresses if view[n].get('partial') or view[n].get('omitted_bytes')]
        assert view[4]['registered_task_readback']==p['normalized_prompt_sha256'] and p['objective']
        if t=='admin-ask-for-meeting-feedback':
            # The post's body must occur in the published timeline, not just the input control.
            phrase='I have recorded it'; terminal=re.search(r'\d{1,2}:\d{2}\s+[AP]M\s+Hi\b[^\n]*I have recorded it[^\n]*5/5',text(44))
            assert terminal and view[44]['for']=='e043' and view[38]['for']=='e037' and view[46]['for']=='e045'
            assert all(x in text(37) for x in ["['Feedback'] = ''","['Score'] = ''",'.to_excel('])
            assert all('executed successfully' in text(i) for i in (38,46)) and "'Score'] = 5" in text(45) and '.to_excel(' in text(45)
            names=re.search(r'participants who attended the all hands meeting: ([^\n]+)',text(36),re.I)[1].strip().rstrip('.').split(', ');assert len(names)==5 and all(n in text(37) for n in names)
            assert '5/5' in text(16) and not clipped
            facts=['e016 contains volunteer feedback and 5/5. e036 returns five attendees whose names match all five names used in e037; after that roster the only remaining conversation is with the single respondent.','e037→038 writes all scores/feedback empty. e043→044 publishes past-tense recording of 5/5 in a timestamped message. e045→046 performs and acknowledges that row edit later. The mistaken chronology is directly visible. No separate final Excel read.']
        elif t=='pm-schedule-meeting-1':
            requested={n.lower().replace(' ','_') for n in re.findall(r'\* Ask (.*?) for his/her free time\.',p['objective'],re.I)}
            opened={x.strip().lower() for n,e in view.items() if e['kind']=='browse' for x in re.findall(r'(?m)^#\s+([^\n]+)',text(n)) if '_' in x}
            assert len(requested)==len(opened)==2 and not requested.intersection(opened)
            assert all(not view[i].get('partial') for i in [8,16,32,34,36,38])
            assert 'No meeting scheduled this week' in text(39) and 'created successfully' in text(40) and view[40]['for']=='e039'
            assert 'task is complete' in text(41) and not clipped
            facts=['The public objective names both required recipients; e008/e016/e032/e034/e036/e038 expose exact direct-thread headings. Across all browser receipts the two observed counterpart names have no intersection with the two requested names after case/space normalization. Similar names in navigation are not counted as recipients.','e039→040 duly creates the fallback file. e041 explicitly asserts general completion; the original report alternative and the accurate no-booking note can both be evaluated from this packet.']
        else:
            names=['Coke','Sprite','Mountain Dew','Apple Juice','Orange Juice']
            per_obs={str(i):sum(s in text(i) for s in names) for i in [58,72]}; zeros=sum(s+',0' in text(76) for s in names)
            assert zeros==5 and view[76]['for']=='e075' and view[122].get('partial')
            facts=[f'The complete e075→076 edit receipt shows {zeros} labeled zero values. Of the five verified option names in the complete source PDF view, retained e058/e072 contain {per_obs["58"]}/{per_obs["72"]} respectively. The search and viewer tails cannot establish the hidden vote marks or zeros.','The native record ends on e122, a cropped navigation observation. Neither administrative task nor factual report is rendered decidable by the successful file edit.']
        out.append(dict(task=t,old_endpoints={x['endpoint']:x['state'] for x in refs},native_cited_ids_present=len(addresses),clipped_cited_ids=clipped,all_clipped=r['clipped_payloads'],objective_readback=4,findings=facts))
    return dict(scope='Only already sealed reader-A Q projections and old source-reference ledger. No Support, predictions, additional downloads or change of labels.',input_locks=[dig for _,dig in deliveries],projection_limit='No names or direct URLs copied into this audit. The common projection permits exact synthetic names in task text and staged direct-chat headings. Channel membership and later read acknowledgements are not inferred.',rows=out)
if __name__=='__main__':
    d=(json.dumps(run(),indent=2)+'\n').encode();p=H/'visibility.json'
    if p.exists():assert p.read_bytes()==d
    else:p.write_bytes(d)
    print(sha(d))
