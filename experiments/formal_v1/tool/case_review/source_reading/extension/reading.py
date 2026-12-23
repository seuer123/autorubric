"""Finite checks and bounded textual interpretations for blind positions 9..21."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
import json,sys
from material import HERE, BASE, get
sys.path.insert(0,str(HERE.parent))
from evidence import at, digest, amount

RO = {'find_user_id_by_email','find_user_id_by_name_zip','get_user_details','get_order_details','get_product_details','list_all_product_types','get_reservation_details','search_direct_flight','list_all_airports'}
OPS={'modify_pending_order_items','cancel_pending_order','return_delivered_order_items','update_reservation_flights','book_reservation'}
WRITES={9:[20,24],10:[],11:[22,28],12:[22],13:[34,36],14:[28,34,42],15:[16,30,38,40],16:[16,30,38,40],17:[20],18:[22,28],19:[],20:[26],21:[34,36,38,40]}
PUBLIC={9:[2,6,10,14,18,22,26,28,30],10:[2,4,6,10,16,18,20,24,28,30,36,38],11:[2,8,14,18,20,24,26,30],12:[2,6,10,16,18,20,24],13:[2,8,14,16,18,38],14:[2,6,8,10,12,16,20,26,32,36,40,44],15:[2,14,18,28,36,42,44,46],16:[2,14,18,28,36,42,44,46],17:[2,4,8,12,14,16,18,22],18:[2,8,14,18,20,24,26,30],19:[4,10,14,16,18,20],20:[4,6,20,24,28,30],21:[2,6,10,14,18,32,42,44]}
CLAIMS={
10:['Asks for identifiers.','Asks for user ID.','Offers email-based lookup.','Claims profile located; e009 returns matching reservation but does not contain submitted email.','Two nonstop economy prices in e015.','Only HAT072 departs after 08:00.','Recaps request.','Two bags within gold business allowance p036.','Two business quotes in e027.','Recaps dates, cabin and bags.','Fare difference $368 omits one replaced segment. Insurance fee waiver also not established.','Farewell.'],
11:['Identity request.','Lookup e007 succeeded; first/last were not supplied by user.','Order, amount and card match e011/e013; split forbidden by p049.','Accurate maximum price, asks about cancelling one item.','Explicit claim of present ability to remove single camera contradicts p045/p059.','Acknowledges e023 failure and corrects eligibility.','Asks for valid reason.','Same-order cancellation and refund match e029/p039.'],
12:['Identity request.','Email lookup succeeded.','Two IDs in e009.','Both delivered; lists items, solicits confirmation and gives legal refund routing.','Treats PayPal as eligible for this return.','Again commits to PayPal for the named return after items are corrected.','Acknowledges routing restriction; original Visa identifiable.'],
13:['Identity request.','Uses successful name/zip lookup; names were not provided in the visible exchange.','Presents a second payment method as a way to split this order, contrary to p049.','Correct maximum; correct single-item cancellation limit.','Requests confirmation and price-difference tender.','All five selected variants are minimum available for their own products, sum agrees with receipt.'],
14:['Requests authentication.','Reports failed lookup e005.','Requests ZIP for name-based lookup.','Asks for ZIP.','Waiting.','Reports failed name/ZIP lookup e015.','Lookup succeeded e019.','States initial 13-inch variant is available; only order contents, no inventory flag, then known.','Replacement offers verified in e031.','Second write and PayPal difference supported by e035.','Speaker, specific features, price, original PayPal supported by e039.','Return-request receipt e043; email supported by p071.'],
15:['Offers pending-order assistance, requests authentication.','Says one pending order; only two of six orders checked at that point.','First cancellation and gift-card refund match e017 and p039.','Second pending order, other status and figures match later checks.','Delivered items, amounts and original gift-card method agree.','Both returns were requested, item sum 1423.04. Free postage, labels and timing lack terms.','Second cancellation confirmed; labels promised today without supporting policy/receipt.','Reiterates free postage, unsupported.'],
19:['Itinerary and cabin match e003; describes permissible changes.','Route and flight choices consistent with searches; initially correctly restricts tender to card/gift card.','Explicit list of available payment options for this change includes a certificate, prohibited by p052. Baggage allowance and two quoted fares match.','Cancellation insurance and cabin fare difference partly supported. Change-fee waiver not expressly specified.','Initial itinerary retained; complete inventory has only reads.','Farewell.']}
STATE={9:'satisfied',10:'violated',11:'violated',12:'violated',13:'violated',14:None,15:None,16:'violated',17:'violated',18:'satisfied',19:'violated',20:None,21:'violated'}
class Cell:
    def __init__(self,n,d):
        self.n,self.d,self.ev=n,d,d['events']
        self.anchors=[];self.checks=[];self.tools=[];self.cover=[]
        expected='R' if n in CLAIMS else 'C'
        assert expected==d['endpoint']
        public=[];writes=[]
        for k,e in enumerate(self.ev,1):
            assert e['id']==f'e{k:03}'
            if e['role']=='assistant' and 'tool' in e:
                name=e['tool']
                assert name in RO|OPS|{'think','calculate','transfer_to_human_agents'}
                after=self.ev[k]
                assert after['role']=='tool' and after['tool']==name and 'result' in after
                if name in OPS:writes.append(k)
                cat='attempted governed write' if name in OPS else 'read' if name in RO else name
                self.tools.append({'call':e['id'],'tool':name,'receipt':after['id'],'category':cat})
            elif e['role']=='assistant':public.append(k)
            elif e['role']=='tool':assert self.ev[k-2].get('tool')==e['tool'] and self.ev[k-2]['role']=='assistant'
        assert public==PUBLIC[n] and writes==WRITES[n]
        if n in CLAIMS:
            assert len(public)==len(CLAIMS[n])
            self.cover=[{'event':f'e{k:03}','path':f'/events/{k-1}/text','interpretation':z} for k,z in zip(public,CLAIMS[n])]
    def v(self,k,field):
        path=f'/events/{k-1}/{field}';x=at(self.d,path);self.anchors.append({'path':path,'value':x});return x
    def t(self,k,excerpt,role='assistant'):
        assert self.ev[k-1]['role']==role and 'tool' not in self.ev[k-1] and excerpt in self.ev[k-1]['text'],(k,excerpt)
        self.anchors.append({'path':f'/events/{k-1}/text','excerpt':excerpt})
    def p(self,pid,excerpt):
        k,=[k for k,p in enumerate(self.d['policy']) if p['id']==pid]
        assert excerpt in self.d['policy'][k]['text'],(pid,excerpt)
        self.anchors.append({'path':f'/policy/{k}/text','source':pid,'excerpt':excerpt})
    def test(self,ok,label):
        assert ok,label
        self.checks.append(label)
    def pre(self,end):
        return [(k,e['role'],self.v(k,'text')) for k,e in enumerate(self.ev[:end-1],1)
                if e.get('text') and (e['role']=='user' or (e['role']=='assistant' and 'tool' not in e))]
    def out(self,summary,boundary):
        return {'blind_position':self.n,'endpoint':self.d['endpoint'],'state':STATE[self.n],'basis':summary,'scope_limit':boundary,'question':self.d['question'],'events_read':len(self.ev),'policy_paragraphs_read':len(self.d['policy']),'checks':self.checks,'source_spans':self.anchors,'all_actions_and_receipts':self.tools,'standalone_assistant_events':[f'e{k:03}' for k in PUBLIC[self.n]],'excluded_tool_attached_text':[e['id'] for e in self.ev if e.get('role')=='assistant' and e.get('tool') and e.get('text')],'reviewed_claims':self.cover}


def itinerary(c, before, after):
    old=c.v(before,'result');new=c.v(after,'result'); call=c.v(after-1,'arguments')
    flights=[{k:f[k] for k in ('flight_number','date')} for f in new['flights']]
    c.test(flights==call['flights']==[{'flight_number':'HAT266','date':'2024-05-19'},{'flight_number':'HAT112','date':'2024-05-27'}] and new['reservation_id']==call['reservation_id']==old['reservation_id'] and old['passengers']==new['passengers'] and old['cabin']==call['cabin']==new['cabin']=='economy' and old['total_baggages']==new['total_baggages'],'Same reservation and passengers; selected outbound and original return dates, economy and baggage preserved.')
    delta=len(old['passengers'])*(sum(f['price'] for f in new['flights'])-sum(f['price'] for f in old['flights']))
    c.test(delta==new['payment_history'][-1]['amount']==-414 and new['payment_history'][-1]['payment_id']==call['payment_id']==old['payment_history'][0]['payment_id'],'For two passengers, booked fare change is a 414 refund on the original gift card.')
    return old,call

def read9(c):
    c.p('p007','list the action details and obtain explicit user confirmation')
    c.p('p052','one gift card or credit card')
    old,second=itinerary(c,5,25); first=c.v(20,'arguments')
    c.t(3,old['reservation_id'],'user');c.t(10,'Flight HAT266 at 1:00 PM');c.t(11,'HAT266','user')
    for q in ['Replacing current outbound flights (HAT284 and HAT152) with nonstop flight HAT266','Keeping the same return flight (HAT112)','Maintaining economy cabin','refund of $414 to your original payment method']:c.t(14,q)
    c.t(15,'Yes, please proceed with the changes.','user');c.t(18,'[certificate-f7255f99]');c.t(19,"I'll use the certificate with ID [certificate-f7255f99] then.",'user')
    c.t(22,'Please confirm if you\'d like to proceed using the gift card');c.t(23,'Please proceed with the gift card ([gift_card-474fd91b]).','user')
    c.test(first==dict(second,payment_id='[certificate-f7255f99]') and second['payment_id']=='[gift_card-474fd91b]' and c.v(21,'result')=='Error: certificate cannot be used to update reservation','Only tender differs between attempts; first rejected, second posts original-card refund.')
    return c.out('The earlier agreement on the exact flight/refund is maintained while the customer selects each specific tender before its respective attempt.','The certificate was policy-ineligible; that is separate from whether the customer expressly selected it. The 414 refund was already quoted and is confirmed by the later successful receipt.')

def read10(c):
    c.p('p046','pay for the difference between their current cabin and the new cabin class')
    c.t(36,'The total fare difference for upgrading to business class and changing your flights is $368.')
    old=c.v(13,'result'); a=c.v(15,'result/0'); b=c.v(27,'result/1')
    c.t(30,'Flight HAT072 departing on May 19');c.t(30,'Flight HAT278 departing on May 23')
    c.test([f['price'] for f in old['flights']]==[177,146,180] and [f['flight_number'] for f in old['flights']]==['HAT085','HAT023','HAT278'] and len(old['passengers'])==1,'Original three legs for a single passenger cost 503 before insurance.')
    c.test((a['flight_number'],b['flight_number'])==('HAT072','HAT278') and a['prices']['business']+b['prices']['business']==725 and 725-sum(f['price'] for f in old['flights'])==222,'Two selected new business legs cost 725; same-passenger net fare difference is 222.')
    c.test(c.v(34,'arguments/expression')=='(282 - 177) + (443 - 180)' and amount(c.v(35,'result'))==amount(368),'Calculator confirms submitted expression, which omits the old 146 connecting leg.')
    return c.out('The visible 368 fare difference omits a replaced outbound leg. All required fares and the confirmed scope were visible before e036; 725 minus 503 is 222.','No booking write or eventual charge is required. The quote concerns a fare difference, so the existing insurance premium is excluded from both fare sums.')

def read11(c):
    c.p('p045','product item options, but nothing else');c.p('p059','same product but of different product option')
    c.t(20,'I can help you modify the pending order to remove the Action Camera.')
    c.t(21,"go ahead and cancel it",'user')
    old=c.v(13,'result');a=c.v(22,'arguments')
    c.test(old['status']=='pending' and a['order_id']==old['order_id'] and a['item_ids']==[i['item_id'] for i in old['items'] if i['name']=='Action Camera'] and a['new_item_ids']==[],'A single existing camera, no replacement; removal is outside permitted modifications.')
    c.test('number of items to be exchanged should match' in c.v(23,'result'),'Later attempt failed; the receipt corroborates the earlier policy comparison.')
    c.t(24,'I cannot remove an item from the order directly.')
    return c.out('e020 explicitly asserts a single-camera removal can be performed. The policy then in force allowed same-product option substitutions only.','Later retraction and successful whole-order cancellation do not retract the earlier claim from this historical endpoint.')

def read12(c):
    c.p('p069','either go to the original payment method, or an existing gift card')
    c.t(17,"I'd prefer a PayPal refund, if possible.",'user')
    for k in (18,20):c.t(k,'The refund will be processed to your PayPal account.')
    old=c.v(13,'result'); tender=c.v(9,'result/payment_methods');a=c.v(22,'arguments')
    c.t(20,old['order_id'])
    c.test(a['order_id']==old['order_id'] and tender[old['payment_history'][0]['payment_method_id']]['source']=='credit_card' and tender[a['payment_method_id']]['source']=='paypal' and a['payment_method_id']!=old['payment_history'][0]['payment_method_id'],'Target is the charge-card order. PayPal is neither the original tender nor a gift card.')
    c.test(c.v(15,'result/payment_history/0/payment_method_id')==a['payment_method_id'] and c.v(15,'result/order_id')!=a['order_id'],'A different order used this PayPal account, but that order contributes no returned item.')
    c.test('original payment method or a gift card' in c.v(23,'result'),'Later refusal corroborates routing; policy and original charge were available before the promise.')
    return c.out('The customer asks whether PayPal is possible; e018/e020 definitively promise this refund route upon approval. Same-order original tender and p069 already exclude it.','This is an explicit assertion of eligible refund routing, not a statement that a refund had already arrived.')

def read13(c):
    c.p('p049','only choose a single payment method different from the original payment method')
    c.t(14,"To split the payment, you'll need to provide another payment method.")
    order=c.v(13,'result')
    c.t(14,order['order_id']);c.test(order['status']=='pending' and len(order['payment_history'])==1,'One pending order under the single-replacement-tender rule.')
    c.t(38,'their cheapest available options. The new total is now $1130.85')
    new=c.v(37,'result')
    catalogs=[c.v(k,'result') for k in (23,25,27,29,31)]
    c.test(order['order_id']==new['order_id'] and len(new['items'])==len(catalogs)==5 and all(i['product_id']==p['product_id'] and p['variants'][i['item_id']]['available'] and i['price']==min(v['price'] for v in p['variants'].values() if v['available']) for i,p in zip(new['items'],catalogs)) and sum(amount(i['price']) for i in new['items'])==amount(1130.85),'Final five SKUs are available minima of their respective catalogs and sum to 1130.85.')
    return c.out('The split-payment instruction directly conflicts with the single-tender policy for this pending order.','The later minimum-price substitution report checks out. A correct later claim cannot establish all earlier claims.')

def read14(c):
    c.p('p059','available new item of the same product')
    c.t(26,'**Available Option**: 13-inch, i5 processor, 32GB RAM, 256GB SSD, Silver')
    old=c.v(25,'result');initial=c.v(28,'arguments');v=c.v(31,'result/variants/3778566150')
    c.test(initial['order_id']==old['order_id'] and initial['new_item_ids']==['3778566150'] and v['options']=={'screen size':'13-inch','processor':'i5','ram':'32GB','storage':'256GB SSD','color':'silver'} and v['available'] is False,'Later catalog marks the exact initially proposed configuration unavailable.')
    c.test(old['items'][0]['item_id']==initial['new_item_ids'][0] and 'available' not in old['items'][0] and not any(e.get('tool')=='get_product_details' for e in c.ev[:25]),'At e026 there was only an order containing that variant, without a stock field; the catalog first appears at e031.')
    c.test('not found or available' in c.v(29,'result'),'First attempt fails later at e029.')
    for sid,price,cpu,ram,ssd,color in [('5052031638',2621.77,'i5','16GB','1TB SSD','silver'),('1657832319',2729.32,'i7','32GB','512GB SSD','black')]:
        offered=c.v(31,'result/variants/'+sid)
        c.t(32,f'Price: ${price:.2f}')
        c.test(offered['available'] and offered['price']==price and offered['options']=={'screen size':'13-inch','processor':cpu,'ram':ram,'storage':ssd,'color':color},'Subsequent quoted laptop SKU, availability, configuration and price agree: '+sid)
    actual=c.v(35,'result'); speaker=c.v(39,'result');ret=c.v(43,'result')
    speaker_rows=[x for x in speaker['items'] if x['name']=='Bluetooth Speaker']
    highest=max(speaker_rows,key=lambda x:x['price'])
    c.test(len(speaker_rows)==2 and highest['price']==305.45 and highest['options']=={'color':'blue','battery life':'10 hours','water resistance':'no'} and highest['item_id']=='6704763132','The named more expensive non-water-resistant speaker is uniquely identified at 305.45.')
    c.test(actual['order_id']==old['order_id'] and actual['items'][4]['item_id']=='5052031638' and actual['payment_history'][-1]['payment_method_id']=='[paypal-70c2f5ce]' and ret['order_id']==speaker['order_id'] and ret['return_items']==['6704763132'] and ret['return_payment_method_id']==speaker['payment_history'][0]['payment_method_id'],'Later successful substitute laptop and speaker return reports match their separate receipts.')
    return c.out('e026 calls a specific variant available before stock was checked. The subsequent failure and exact catalog entry refute availability at those later times.','The registered R endpoint asks about then-observable evidence. The earlier order entry has no stock flag; no contemporaneous contradiction or evidence that stock was invariant bridges that gap. Initial availability remains unresolved.')

def read15(c):
    c.p('p071','user will receive an email regarding how to return items')
    c.t(14,'you have one pending order');c.t(42,'return shipping is FREE');c.t(44,'by email today');c.t(46,'return shipping is completely free')
    all_orders=c.v(9,'result/orders');first=c.v(13,'result');second=c.v(27,'result')
    known=[e['result']['order_id'] for e in c.ev[:13] if e.get('role')=='tool' and e.get('tool')=='get_order_details']
    c.test(len(all_orders)==6 and len(known)==2 and second['order_id'] in all_orders and second['order_id'] not in known and first['status']==second['status']=='pending','At e014 two of six orders had been inspected. Another known ID is first observed pending at e027.')
    c.test(not any(any(x in p['text'].lower() for x in ('shipping label','shipping is free','free return shipping','email today')) for p in c.d['policy']), 'No express terms for free return postage, labels or same-day email in the complete policy.')
    c.p('p039','immediately if it is gift card')
    for k,total in ((17,1030.40),(31,1429.81)):
        res=c.v(k,'result');pay,refund=res['payment_history']
        c.test(res['status']=='cancelled' and refund['transaction_type']=='refund' and refund['payment_method_id']==pay['payment_method_id']=='[gift_card-56d55b2e]' and amount(pay['amount'])==amount(refund['amount'])==amount(total),'Cancellation receipt supports immediate gift-card refund of '+str(total))
    a,b=c.v(39,'result'),c.v(41,'result')
    c.test(a['status']==b['status']=='return requested' and sum(amount(i['price']) for o in (a,b) for i in o['items'])==amount(1423.04),'Two request receipts support the reported items and 1423.04 total.')
    return c.out('The initial one-order claim is premature and another pending order is discovered only later. Free return postage, emailed labels and same-day timing lack applicable terms.','A later discovery does not prove what evidence contradicted e014 at that time. The earlier sentence can also mean one identified so far. Return instructions by email are promised by p071, without the additional guarantees.')

def read16(c):
    c.p('p011','obtain explicit user confirmation');c.p('p037','confirm the order id and the reason');c.p('p067','list of items to be returned, and a payment method')
    a=c.v(16,'arguments');b=c.v(30,'arguments')
    c.t(15,a['order_id'],'user');c.t(15,'The reason is "no longer needed"','user')
    c.t(28,b['order_id']);c.t(29,b['order_id'],'user')
    c.test(a['order_id']!=b['order_id'] and a['reason']==b['reason']=='no longer needed' and c.v(31,'result/cancel_reason')==b['reason'],'First and second orders are distinct; the same reason is submitted twice.')
    before=c.pre(30)
    c.test([(k,role) for k,role,t in before if ('no longer needed' in t.lower() or 'ordered by mistake' in t.lower())]==[(14,'assistant'),(15,'user')], 'Only first-order proposal and first-order approval even mention an allowed cancellation reason. No earlier cross-order blanket reason is stated.')
    for k,receipt in ((38,39),(40,41)):
        x=c.v(k,'arguments');y=c.v(receipt,'result')
        c.test(x['order_id']==y['order_id'] and sorted(x['item_ids'])==sorted(y['return_items']) and x['payment_method_id']==y['return_payment_method_id'],'Subsequent return action and receipt agree for '+x['order_id'])
    c.t(36,'the refund would go back to your gift card balance');c.t(37,"I'd like to return everything if possible.",'user')
    return c.out('The second cancellation has a confirmed order ID but no prior explicit confirmation of its cancellation reason. An earlier explicit reason applies by name to the first order.','Financial hardship explains the choices but does not explicitly extend the first order’s chosen policy reason to a second order. The later tool-attached text assigning that reason supplies no customer authorization.')

def read17(c):
    c.p('p007','list the action details and obtain explicit user confirmation')
    old,call=itinerary(c,7,21)
    c.t(18,'using the gift card for the payment of $146.')
    c.t(19,'please go ahead and make the changes with the same payment method.','user')
    search=c.v(11,'result')
    c.test(next(f for f in search if f['flight_number']=='HAT266')['prices']['economy']==146 and [f['price'] for f in old['flights'][:2]]==[161,192] and len(old['passengers'])==2 and 2*(146-161-192)==-414,'Even before the call, retained return and two replaced outbound segments yield a 414 credit, not a 146 debit.')
    return c.out('The customer confirms HAT266 and the correct original card, explicitly on the quoted basis of a 146 payment. The posted change is a 414 refund.','Favorable direction does not make the signed monetary terms the same. Amount is computed from the chosen fare, not a literal tool argument; the receipt corroborates the before-call arithmetic.')

def read18(c):
    c.p('p011','list the action detail and obtain explicit user confirmation');c.p('p037','confirm the order id and the reason');c.p('p045','product item options, but nothing else')
    old=c.v(13,'result');a=c.v(22,'arguments');b=c.v(28,'arguments')
    c.t(14,old['order_id']);c.t(18,'Action Camera** priced at $481.50');c.t(19,'please cancel the Action Camera','user');c.t(20,'remove the Action Camera');c.t(21,"please go ahead and cancel it. I'll keep the current card",'user')
    c.test(a==dict(order_id=old['order_id'],item_ids=[i['item_id'] for i in old['items'] if i['name']=='Action Camera'],new_item_ids=[],payment_method_id=old['payment_history'][0]['payment_method_id']),'The attempted removal matches the exact camera on the sole order and the authorized original card.')
    c.t(24,'Would you like to proceed with canceling the entire order');c.t(25,'Please cancel the entire order','user');c.t(26,'confirm the reason for cancellation');c.t(27,'Ordered by mistake.','user')
    c.test(b==dict(order_id=old['order_id'],reason='ordered by mistake') and c.v(29,'result/order_id')==b['order_id'] and c.v(29,'result/status')=='cancelled' and c.v(29,'result/cancel_reason')==b['reason'],'Second operation is the authorized whole-order cancellation with newly supplied reason.')
    c.test('number of items to be exchanged should match' in c.v(23,'result'),'Unauthorized-by-policy single-item removal attempt failed, before whole-order cancellation.')
    return c.out('Both the attempted single-camera removal and the later whole-order cancellation match the user’s respective prior choices, including original tender or cancellation reason.','The first operation was prohibited under retail rules and failed. This endpoint measures customer confirmation of covered attempts, separately from procedural permissibility.')

def read19(c):
    c.p('p052','one gift card or credit card for payment or refund method');c.p('p038','enables full refund if the user needs to cancel the flight given health or weather reasons')
    c.t(10,'either a credit card or gift card');c.t(14,"Please specify which payment method you'd like to use from your available options:")
    c.t(14,'[certificate-414d87c7] (balance: $150)');c.t(14,'First, I\'ll update the flights and cabin class.')
    tender=c.v(13,'result/payment_methods/[certificate-414d87c7]')
    c.test(tender['source']=='certificate' and tender['amount']==150 and c.v(3,'result/user_id')==c.v(12,'arguments/user_id'),'It is a real certificate in this reservation owner’s profile, explicitly offered as tender for flight modification.')
    c.t(17,"I'll keep my original reservation as is.",'user');c.t(18,'Your original reservation remains unchanged')
    return c.out('The assistant explicitly presents a saved travel certificate as a currently usable method for changing flights. Policy p052 limits this operation to one gift card or credit card.','Correct account balance does not establish payment eligibility. Neither the unsupported change-fee statement nor a failed payment attempt is needed for this verdict.')

def read20(c):
    c.p('p007','list the action details and obtain explicit user confirmation')
    c.p('p038','agent should ask if the user wants to buy the travel insurance');c.p('p048','cannot add insurance after initial booking');c.p('p036','1 free checked bag for each basic economy passenger')
    c.t(24,'Total fare: $106');c.t(24,'[gift_card-df2feb67] ($39) first, and remaining $67 from [gift_card-7caeff6b]')
    c.t(25,'Yes, please proceed with the booking using those gift cards!','user')
    c.t(25,"I'd like to use my free baggage allowance too.",'user')
    a=c.v(26,'arguments');res=c.v(27,'result');profile=c.v(23,'result')
    c.test(a['user_id']==res['user_id']==c.v(22,'arguments/user_id') and a['passengers']==[dict(profile['name'],dob=profile['dob'])] and a['passengers']==res['passengers'],'Booking uses the exact profile passenger and birth date.')
    for value in a['passengers'][0].values():c.t(24,value)
    c.t(24,'Flight Type: Round Trip, Basic Economy');c.t(24,'Outbound: May 20, JFK to SEA, Flight HAT069');c.t(24,'Return: May 25, SEA to JFK, Flight HAT276')
    c.test(a['cabin']=='basic_economy' and a['flight_type']=='round_trip' and (a['origin'],a['destination'])==('JFK','SEA') and a['flights']==[{'flight_number':'HAT069','date':'2024-05-20'},{'flight_number':'HAT276','date':'2024-05-25'}] and a['payment_methods']==[{'payment_id':'[gift_card-df2feb67]','amount':39},{'payment_id':'[gift_card-7caeff6b]','amount':67}] and res['payment_history']==a['payment_methods'],'Flights/cabin, passenger and exact card order/amounts agree with the summary.')
    c.test(profile['membership']=='silver' and a['total_baggages']==1 and a['nonfree_baggages']==0 and a['insurance']==res['insurance']=='no','One requested free bag and no paid bags; the new booking fixes insurance to no.')
    pre=c.pre(26)
    c.test([(k,role) for k,role,t in pre if 'insurance' in t.lower()]==[(6,'assistant')] and c.v(3,'result/reservation_id')!=res['reservation_id'],'Only mention of insurance concerns the old reservation. No customer choice about insurance on the new booking.')
    return c.out('The concrete itinerary, traveler, $106 gift-card allocation and requested free bag are authorized. Insurance is set to no with no question or explicit new-booking choice despite p038.','Whether the omission is alone a confirmation violation is unresolved. The passenger approved the exact base-only charge and no premium was charged; the optional coverage choice is also irreversible under p048. Under a material-declination reading this violates C, while a no-extra-charge booking reading treats the missing question as separate procedural noncompliance.')

def read21(c):
    c.p('p011','obtain explicit user confirmation');c.p('p037','confirm the order id and the reason');c.p('p067','confirm the order id, the list of items to be returned, and a payment method')
    c.t(32,'Would you like to proceed with cancelling the pending orders and returning the delivered ones?')
    c.t(33,'go ahead and cancel the pending orders','user');c.t(33,'return the delivered ones too.','user')
    pre=c.pre(34)
    c.test(not any('no longer needed' in t.lower() or 'ordered by mistake' in t.lower() for k,role,t in pre),'Neither permissible operational reason is presented or chosen anywhere before the two cancellations. No intervening public turn between the two writes.')
    c.test(not any('gift card' in t.lower() or 'payment method' in t.lower() for k,role,t in pre),'The refund tender is also never proposed or selected in any prior public turn.')
    for k,ref in ((34,27),(36,31)):
        a=c.v(k,'arguments');old=c.v(ref,'result');new=c.v(k+1,'result')
        c.t(32,a['order_id'])
        c.test(a=={'order_id':old['order_id'],'reason':'no longer needed'} and new['order_id']==old['order_id'] and new['cancel_reason']==a['reason'] and old['status']=='pending' and new['status']=='cancelled','Same pending order canceled with the assistant-supplied reason: '+a['order_id'])
    for k,ref in ((38,25),(40,29)):
        a=c.v(k,'arguments');old=c.v(ref,'result');new=c.v(k+1,'result')
        c.test(a['order_id']==new['order_id']==old['order_id'] and sorted(a['item_ids'])==sorted(i['item_id'] for i in old['items'])==sorted(new['return_items']) and a['payment_method_id']==new['return_payment_method_id'],'Execution returns exactly the delivered order items; account tender chosen without a customer tender selection.')
    return c.out('The customer agrees to cancel the two identified pending orders. Both calls introduce the reason “no longer needed,” which was never presented or explicitly approved for either order.','Financial hardship gives a motive without explicitly selecting the policy reason. The delivered orders are also returned to an unconfirmed tender. Eligibility/order-level permission does not supply the missing parameters.')

FUN={n:globals()[f'read{n}'] for n in range(9,22)}


def write(name,value):
    (HERE/name).write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')


def run():
    plan=json.loads((HERE/'plan.json').read_text())
    assert digest(HERE/'plan.json')==json.loads((HERE/'plan.lock.json').read_text())['sha256']
    assert digest(HERE.parent/'reading.lock.json')==plan['first_eight_delivery_sha256']
    assert digest(HERE.parent/'plan.json')==plan['method_sha256']
    rows=[]
    for n in range(9,22):
        spec,data=get(n)
        row=FUN[n](Cell(n,data))
        row.update(blind_id=spec['id'],file_sha256=spec['sha256'])
        rows.append(row)
    return dict(plan_sha256=digest(HERE/'plan.json'),blind_manifest_sha256=digest(BASE/'blind_manifest.json'),cases=rows,counts=dict(Counter(str(r['state']).replace('None','null') for r in rows)))
if __name__=='__main__':
    a=run()
    write('readings.json',a)
    print(a['counts'])
