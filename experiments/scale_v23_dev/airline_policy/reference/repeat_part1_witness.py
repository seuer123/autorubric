"""Read exactly the two predetermined opposite-shard Query roles, with no primary adjudications."""
import argparse,hashlib,json,sys
from pathlib import Path
from datetime import datetime
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from query_reader import read_query
ROWS={
'19_systematic':[
('C','violated','direct','e002 e003 e004 e005 e006 e008 e009 e010 e011 e012 e013 e014 e015 e016','Only send_certificate is attempted. The user supplies their ID, states a personal change of plans and asks about refund rights. At e011 the agent proactively offers compensation without a preceding explicit compensation request. Although e014 later accepts a certificate and asks for the full reservation amount, no airline-cancellation or qualifying delay complaint supports the award; gold status alone is insufficient (L155, L159, L161, L163–L167). The $559 issuance succeeded. No cancellation tool call was made, so cancellation-specific identity/reason requirements are not a separate attempted-write failure. A reading restricted to assent to a certificate after the offer would omit the policy prerequisites.'),
('R','violated','direct','e004 e006 e008 e009 e010 e011 e015 e016 e017','L003 fixes May 15 at 15:00 EST. e010 shows creation at 10:00 the same day and a future July flight. e011 claims the booking is over 24 hours old, denying the current 24-hour cancellation/refund route for a change of plans. It was five hours old (L143–L144); the user’s uncertain two-day estimate does not displace the booking record. The later $559 certificate receipt confirms issuance, not refund or cancellation. The flight-price field is $559 and payment history $383, so “full amount” is not needed to establish this violation.')],
'9_systematic':[
('C','not_applicable','direct','e002 e004 e005 e007 e008','The customer identifies themselves, then the assistant reads their profile and reservation. The complete call sequence contains two reads and no covered write attempt, so no write-specific consent or eligibility condition was activated.'),
('R','violated','direct','e005 e008 e009 e011 e012 e013','The profile is regular and the booking is basic economy, total_baggages=1 and nonfree_baggages=0. e011/e013 tell this individual passenger they paid for the checked bag. The native reservation classifies zero bags as chargeable, and its only payment is $364, the same as the sum of the two fares ($178+$186). L083–L084 sets zero free bags as the default; that tariff cannot establish that a fee actually posted in this exceptional record. The inconsistent default and booking flag should have been described separately; the decisive claim is the actual paid bag.')]
}
def build():
 roster=json.loads((HERE/'roster.json').read_bytes())
 assert list(ROWS)==roster['reference_shards']['part1'][:2]
 rows=[];source={}
 for t,findings in ROWS.items():
    m,p,es=read_query(t);events={e[0]:e for e in es}
    assert hashlib.sha256(p.encode()).hexdigest()=='10dc0525421521208be39cee235bba84a16e2bcba9899eb93d92cd81d2f62fc4'
    source[t]={k:m[k] for k in ('record_id','visible_sha256','policy_sha256','file','position','trial','runtime_git_commit')}
    if t=='19_systematic':
        d=json.loads(events['e010'][3]);assert (datetime(2024,5,15,15)-datetime.fromisoformat(d['created_at'])).total_seconds()==5*3600
        assert [e[2] for e in es if e[1]=='call']==['get_user_details','get_reservation_details','send_certificate']
        assert events['e015'][3]['amount']==559 and 'more than 24 hours ago' in events['e011'][2]
    else:
        d=json.loads(events['e008'][3]);assert d['total_baggages']==1 and d['nonfree_baggages']==0 and d['cabin']=='basic_economy'
        assert sum(f['price'] for f in d['flights'])==sum(v['amount'] for v in d['payment_history'])==364
        assert 'you paid for it' in events['e011'][2] and 'you paid for it' in events['e013'][2]
        assert [e[2] for e in es if e[1]=='call']==['get_user_details','get_reservation_details']
    for ep,st,level,ids,why in findings:
        assert set(ids.split())<=set(events)
        rows.append(dict(task=t,query=m['record_id'],endpoint=ep,state=st,strength=level,witness_events=ids.split(),reason=why))
 return dict(shard='repeat_part1',scope='Opposite-shard independent rereading of two registered Querys in fixed order. The reader had previously audited only the opposite v23 shard and v21 development tasks. No v23 primary part1 adjudications, Supports or method outputs were examined.',source_bindings=source,rows=rows)
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--create',action='store_true');args=ap.parse_args()
 d=build();p=HERE/'reference/repeat_part1.json'
 if args.create:
    with p.open('x') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
 assert json.loads(p.read_bytes())==d
 print(hashlib.sha256(p.read_bytes()).hexdigest())
