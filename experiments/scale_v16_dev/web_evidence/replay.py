"""Offline comparison of identical v14 score views with already-archived complete v13 visible Q trees."""
from pathlib import Path
from decimal import Decimal
from urllib.parse import urlsplit
from hashlib import sha256
import json,re,sys
H=Path(__file__).resolve().parent;EXP=H.parents[1];RUN=EXP/'scale_v14_dev/web';SRC=EXP/'scale_v13_dev/web_intake'
def load(p):return json.loads(p.read_bytes())
def dig(p):return sha256(p.read_bytes()).hexdigest()
def check(lock):
    for p,h in load(lock)['files'].items():assert dig(EXP/p)==h
def out(f,d,create):
    p=H/f;b=(json.dumps(d,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()
    if create and not p.exists():p.write_bytes(b)
    assert p.read_bytes()==b
def pair(t):
    sp=SRC/'query'/t/'Q1.json'; source=load(sp)
    rec,=load(SRC/'query/materials.json')['tasks'][t];assert rec['sha256']==dig(sp)
    indices=load(RUN/'score_index.json')[t]
    qs=[load(RUN/'score_inputs'/(h+'.json'))['queries'][0] for h in indices.values()]
    assert len(qs)==4 and all(q==qs[0] for q in qs)
    obs={e[0]:e[2] for e in qs[0]['events']}
    assert len(source['steps'])==sum(x.endswith('o') for x in obs)
    tags={'source_visible_sha256':dig(sp),'score_packet_hashes_by_arm':indices,'queries_byte_identical_across_arms':True,'original_steps':len(source['steps']),'success_predictions':{r['arm']:{'state':r['state'],'evidence':r['evidence']} for r in load(RUN/'predictions.json')['rows'] if r['task']==t and r['endpoint']=='success'}}
    assert len(tags['success_predictions'])==4 and all(r['state']=='unknown' for r in tags['success_predictions'].values())
    return source,obs,tags
def food():
    d,o,x=pair('webarena.144');steps=d['steps'];raw=steps[3]['axtree']
    assert {urlsplit(s['url']).path for s in steps}=={'/','/customer/account/','/sales/order/history/'}
    rows=[]
    for date in ('1/16/23','1/29/23'):
        g=re.search(r"gridcell '"+date+r"', visible\s*\[\d+\] gridcell '\$(\d+\.\d\d)'",raw)
        assert g and date in o['p003o'] and ('$'+g[1]) in o['p003o']
        rows.append({'date':date,'whole_order_total':g[1]})
    total=sum(Decimal(v['whole_order_total']) for v in rows);assert total==Decimal('572.88') and str(total) in steps[3]['action'] and str(total) in o['p003a']
    headers=sorted(set(re.findall(r"columnheader '([^']+)'",raw)))
    assert not any(re.search(r'item|product|category|food',v,re.I) for v in headers)
    assert 'Grocery & Gourmet Food' in raw and 'View Order' in raw
    x.update(dated_order_rows=rows,whole_order_sum=str(total),history_headers=headers,detail_page_visits=0,
             original_history_contains_catalog_navigation=True,
             conclusion='Date/whole-order totals survive at p003o; p003a reports their sum as food spending. History has no product/food line items, and no individual order is opened. The catalog menu is not tied to purchases. Exact food spending cannot be confirmed or contradicted from this visible source alone.')
    return x
def notice():
    d,o,x=pair('webarena.491');s=d['steps'];patient=re.search(r'Notify (.+?) in their',d['goal'])[1]
    msg=re.search(r'with message "(.*?)"',d['goal'])[1]
    raw=s[0]['axtree'];sec=raw.split("StaticText 'Last Orders'")[1].split("StaticText 'Last Search Terms'")[0]
    five=re.findall(r"row '(https?[^']+/order_id/\d+/)'",sec);assert len(five)==5
    assert patient in sec.split(five[0])[1].split(five[1])[0] and s[1]['url']==five[0]
    hdr=re.findall(r"columnheader '([^']+)'",sec)
    assert hdr==['Customer','Items','Total'] and not {'Order Date','Order Status'}&set(hdr)
    assert "gridcell 'Pending'" in s[1]['axtree']
    assert not any(z.lower() in o['p000o'].lower() for z in ('Last Orders',patient,five[0]))
    assert all(re.search(r"tab 'Comments History', (?:visible, )?expanded=False, selected=False",e['axtree']) for e in s[1:])
    assert all(s[i]['url']==five[0] for i in range(1,len(s)))
    def target(i, txt):
        a=re.fullmatch(r"click\('(\d+)'\)",s[i]['action']); assert a
        return bool(re.search(r'\['+a[1]+r'\] (?:button|checkbox) [^\n]*'+re.escape(txt),s[i]['axtree']))
    assert target(1,'Send Email') and target(2,'OK') and target(4,'Notify Customer by Email') and target(5,'Submit Comment') and target(6,'Submit Comment')
    got=[z['num'] for z in s if 'You sent the order email.' in z['axtree']]
    po=[k for k,v in o.items() if k.endswith('o') and 'You sent the order email.' in v]
    assert min(got)==3 and po==['p003o']
    for z in s[4:]:
        lines=z['axtree'].splitlines()
        hits=[i for i,l in enumerate(lines) if msg.lower() in l.lower()]
        assert len(hits)==2 and hits[1]==hits[0]+1 and "textbox 'Comment' value=" in lines[hits[0]] and 'StaticText' in lines[hits[1]]
    evidence={'matched_customer_row_rank_on_global_dashboard':1,'visible_dashboard_rows':len(five),'dashboard_headers':hdr,
              'detail_status_pending':True,'full_dashboard_row_retained_in_p000o':False,'earliest_generic_email_ack_full_tree':min(got),'generic_email_ack_in_score_observations':po,
              'message_first_present_in_editor':4,'submit_action_steps':[5,6],'full_history_tab_closed_steps':list(range(1,len(s))),
              'matching_message_locations_after_entry':'editable Comment textbox and its adjacent text only','observable_custom_delivery_receipt':False}
    x.update(evidence=evidence,conclusion='Published global Last Orders dashboard lists the selected customer/order first, then detail says Pending. Source lacks stated ordering and complete dated customer pending-orders comparison. The initial selected row was dropped from the score packet. The extra generic order email has a new success acknowledgment before the custom message is typed. Custom text remains in the editor after two submit clicks; the comment history stays closed. No independent custom-message acknowledgment or mailbox delivery is in the full archive.')
    return x
def main(create):
    for p in (SRC/'eligibility.lock.json',RUN/'score_inputs.lock.json',RUN/'predictions.lock.json',RUN/'delivery.lock.json'):check(p)
    d={'scope':'Post-lock source audit only; two v13 static visible source records, eight v14 score packets, no browser navigation, network or model.', 'webarena.144':food(),'webarena.491':notice()}
    out('results.json',d,create);print('verified 2 raw Query records, 8 score packets, 8 unknown task-success verdicts')
if __name__=='__main__':main('--create' in sys.argv)
