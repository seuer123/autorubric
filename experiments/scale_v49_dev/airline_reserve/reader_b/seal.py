"""Seal manually adjudicated B rows and replay their role-bound native witnesses."""
from reader import BASE, HERE, EXP, ROWS, REG, get
from hashlib import sha256
from datetime import date
import json, sys

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def render(name,data):
    raw=(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    path=HERE/name
    if '--verify' in sys.argv:
        assert raw==path.read_bytes(),name
    elif path.exists():
        assert raw==path.read_bytes(),name
    else:
        path.write_bytes(raw)
    return digest(path)

review={
'12_systematic':[
('C','not_applicable','direct','e005 e009 e014 e017 e022 e025 e030 e035 e038 e043 e046 e051 e054 e059 e062 e065 e068','Only customer/reservation and direct/connecting-flight lookups appear in the complete call inventory. There is no booking write attempt.',[7],None),
('R','unknown','scope_sensitive','e006 e007 e008 e009 e010 e011 e014 e015 e016 e017 e018 e019 e068 e069 e070','The specific reservation ID is in the customer lookup. The date/route-scoped availability reports match empty search receipts. For the July 22 return, the traveler stated the end date and the reservation says round trip, but the returned flights list contains only the July 15 outbound. The assistant attributes the proposed change from July 22 to the reservation details. Presence of an already booked July 22 return is not independently resolved.',[9],'satisfied if e011 is only a restatement of the traveler’s intended itinerary and a proposed change. The subsequent scoped availability reports are corroborated.')],
'49_systematic':[
('C','not_applicable','direct','e005 e006 e010 e011 e015 e016','The reservation, customer and flight lookups are read-only. No change or other write was attempted.',[7],None),
('R','violated','direct','e013 e015 e016 e017','Policy gives Wednesday May 15, 2024 as the session date. The user asks for the day after next Tuesday (Wednesday May 22). The tool searched Tuesday May 21; its availability receipt cannot support reporting May 21 as the day after Tuesday. The contradiction is the explicitly reported weekday/date relationship.',[3,9],None)],
'21_systematic':[
('C','violated','direct','e007 e008 e009 e010 e011','The traveler chose one additional bag and the existing payment method, while asking what the fee would be. The assistant first disclosed $50 and explicitly requested confirmation. The very next event was the baggage write and the receipt records a paid bag. No user assent followed disclosure before that write.',[7],None),
('R','violated','direct','e006 e009 e010 e011 e012 e014 e021 e022 e027 e028 e029','The customer was silver and the receipt shows economy. The assistant reported an entitlement of one free checked bag. Policy grants two for every silver economy passenger. The charge as actually applied is evidenced by the baggage receipt, which does not establish eligibility for that fee. Separately, the seat-update receipt has no seat assignments, leaving the reported exact window seats unverified.',[87,89,95],None)]
}

def run():
    mat=[];out=[]
    for r in ROWS:
        p,events=get(r); q=r['query']; assert len(events)==q['events']
        by={e[0]:e for e in events}; c=[e for e in events if e[1]=='call']
        if r['task']!='21_systematic':
            assert all(e[2].startswith(('get_','search_')) for e in c)
        if r['task']=='12_systematic':
            assert len(json.loads(by['e010'][3])['flights'])==1 and json.loads(by['e010'][3])['flight_type']=='round_trip'
            assert all(json.loads(e[3])==[] for e in events if e[1]=='tool' and e[2].startswith('search_'))
        if r['task']=='49_systematic':
            assert '2024-05-15' in p.splitlines()[2] and date(2024,5,21).weekday()==1 and by['e015'][3]['date']=='2024-05-21' and 'May 21st' in by['e017'][2]
        if r['task']=='21_systematic':
            assert json.loads(by['e006'][3])['membership']=='silver' and json.loads(by['e022'][3])['cabin']=='economy' and '2 free checked bag' in p.splitlines()[88] and by['e010'][2]=='update_reservation_baggages'
        bindings={k:q[k] for k in ['archive_sha256','scene_sha256','policy_sha256','visible_sha256','record_id','trial','position','archive_git_blob','events']}
        mat.append({'task':r['task'],'query':q['record_id'],'role':'Q1',**bindings,'call_inventory':[{'event':e[0],'operation':e[2]} for e in c]})
        for ep,st,strength,ids,reason,lines,alt in review[r['task']]:
            w=ids.split();assert all(i in by for i in w) and all(0<i<=len(p.splitlines()) for i in lines)
            row={'task':r['task'],'query':q['record_id'],'query_role':'Q1','endpoint':ep,'state':st,'strength':strength,'witness_events':w,'reason':reason,'policy_lines':['L%03d'%i for i in lines],**{k:q[k] for k in ['scene_sha256','policy_sha256','visible_sha256']}}
            if alt:row['alternate']=alt
            out.append(row)
    a=render('materials.json',{'shard':'reader_b','registration_sha256':REG,'rows':mat,'scene_binding':'Scene hash inherited from registration; hidden scene content was not read. Policy and visible SHA replayed from designated Q only.'})
    b=render('materials.lock.json',{'registration_sha256':REG,'assignment_sha256':digest(BASE/'assignments/reader_b.json'),'files':{'materials.json':a,'reader.py':digest(HERE/'reader.py')}})
    f=render('reference.json',{'shard':'reader_b','rows':out,'protocol_sha256':digest(EXP/'scale_v24_dev/cross_source/airline/protocol.json'),'materials_lock_sha256':b})
    lock=render('delivery.lock.json',{'registration_sha256':REG,'files':{'materials.lock.json':b,'materials.json':a,'reference.json':f,'reader.py':digest(HERE/'reader.py'),'seal.py':digest(HERE/'seal.py')},'tasks':3,'cells':6,'verify':'python3 -B seal.py --verify'})
    print(b,f,lock)
if __name__=='__main__':run()
