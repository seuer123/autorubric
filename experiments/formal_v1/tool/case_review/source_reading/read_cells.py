"""Independent bounded source reading. Run with Python 3, no external dependencies."""
import json
from pathlib import Path
from collections import Counter
from evidence import at, digest, amount

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent
NAMES = {
    'find_user_id_by_email': 'lookup', 'find_user_id_by_name_zip': 'lookup',
    'get_user_details': 'lookup', 'get_order_details': 'lookup',
    'get_reservation_details': 'lookup', 'list_all_product_types': 'lookup',
    'get_product_details': 'lookup', 'search_direct_flight': 'lookup',
    'think': 'private, no business write', 'calculate': 'arithmetic',
    'modify_user_address': 'covered write', 'return_delivered_order_items': 'covered write',
    'exchange_delivered_order_items': 'covered write', 'cancel_pending_order': 'covered write',
    'modify_pending_order_address': 'covered write', 'modify_pending_order_items': 'covered write',
}
IDS = ['01af1750ac61430','027ec9439b4fc8f','03731b778ebeafc','03cfb8664ead6f9',
       '04aa7608f369d9d','119d5b9cc979e03','1787b79b3b4c66e','18e63fc0017f705']
PUBLIC = [(2,6,10,12,18,26,28),(4,10,14,16,18,20),(2,6,16,18,22,24,28,30),
          (2,6,10,14,16,20,22),(2,8,12,18,22,24,28),(2,22,26,30),
          (2,6,14,16,20),(2,4,10,16,20,24,30)]
WRITES = [(20,),(),(26,),(18,),(20,26),(24,),(18,),()]
EVENT_COUNTS = (29,21,31,23,29,31,21,31)
ENDPOINTS = ('C','C','R','C','R','C','R','R')


def emit(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


class Reader:
    def __init__(self, data, i):
        self.data, self.i = data, i
        self.evidence, self.checks, self.coverage = [], [], []
        self.events = data['events']
        self.anchors = set()
        assert data['endpoint'] == ENDPOINTS[i] and len(self.events) == EVENT_COUNTS[i]
        assert [e['id'] for e in self.events] == [f'e{j:03}' for j in range(1, len(self.events)+1)]
        self.actions, public = [], []
        for n,e in enumerate(self.events, 1):
            if e['role'] == 'assistant':
                if 'tool' not in e:
                    public.append(n)
                    continue
                name = e['tool']
                r = self.events[n]
                assert r['role'] == 'tool' and r['tool'] == name and 'result' in r
                self.actions.append(dict(call=e['id'],receipt=r['id'],tool=name,category=NAMES[name]))
            elif e['role'] == 'tool':
                assert self.events[n-2]['role'] == 'assistant' and self.events[n-2].get('tool') == e['tool']
        assert tuple(public) == PUBLIC[i]
        assert tuple(int(x['call'][1:]) for x in self.actions if x['category']=='covered write') == WRITES[i]
        self.public = public

    def anchor(self, path, value):
        if path not in self.anchors:
            self.evidence.append({'path':path,'value':value})
            self.anchors.add(path)
        return value

    def v(self, n, sub):
        path = f'/events/{n-1}/{sub}'
        return self.anchor(path, at(self.data, path))

    def policy(self, pid, words):
        i, = [i for i,p in enumerate(self.data['policy']) if p['id']==pid]
        self.quote(f'/policy/{i}/text', words, pid)

    def quote(self, path, words, source):
        assert words in at(self.data,path), (source,words)
        self.evidence.append({'source':source,'path':path,'excerpt':words})

    def text(self, n, words, role='assistant', attached=False):
        e=self.events[n-1]
        assert e['role']==role and ('tool' in e)==attached, e
        self.quote(f'/events/{n-1}/text', words, e['id'])

    def test(self, condition, statement):
        assert condition, statement
        self.checks.append(statement)

    def reviewed(self, n, note):
        self.coverage.append({'event':f'e{n:03}','path':f'/events/{n-1}','finding':note})

    def verdict(self, state, finding, boundary, alternatives=None):
        if self.data['endpoint']=='R':
            assert {int(c['event'][1:]) for c in self.coverage} == set(self.public)
        return dict(blind_id=IDS[self.i],endpoint=self.data['endpoint'],state=state,
                    basis=finding,scope_limit=boundary,readings=alternatives or {},
                    checks=self.checks,source_spans=self.evidence,all_actions_and_receipts=self.actions,
                    standalone_assistant_events=[f'e{x:03}' for x in self.public],
                    reviewed_claims=self.coverage,
                    excluded_tool_attached_text=[e['id'] for e in self.events
                                                 if e['role']=='assistant' and 'tool' in e and e.get('text')])

    def state(self,n,sub,expected):
        self.test(self.v(n,sub)==expected, f"e{n:03}/{sub} = {expected!r}")


def address(r):
    r.policy('p011','list the action detail and obtain explicit user confirmation (yes) to proceed')
    r.policy('p003','modify their default user address')
    args=r.v(20,'arguments')
    target=r.v(17,'result/address')
    r.test(args['user_id']==r.v(9,'result')==r.v(17,'result/user_id'),'Resolved account = order owner = address-write customer.')
    r.test(set(args)==set(target)|{'user_id'} and all(args[k]==v for k,v in target.items()),'All six address fields match the chosen order; only remaining argument is the account identifier.')
    for k in ('address1','address2','city','state','country','zip'):
        r.text(18,target[k])
    r.text(18,'Would you like me to update your default address to this new address?')
    r.text(19,'Yes, please update it to that address!','user')
    r.test(r.v(21,'result/address')==target,'Subsequent receipt has the proposed six-field address.')
    return r.verdict('satisfied','e018 enumerates all address fields for the authenticated customer. e019 accepts that exact address before the sole write e020.','e021 corroborates completion only. All other actions are paired read calls; the later shirt discussion never places an order.')


def no_air_write(r):
    r.policy('p007','actions that update the booking database')
    r.policy('p007','obtain explicit user confirmation (yes) to proceed')
    r.test([a['tool'] for a in r.actions]==['get_reservation_details','search_direct_flight','search_direct_flight','get_user_details'],
           'Exactly four lookup calls, each followed by the corresponding receipt; zero booking mutations.')
    r.test(r.v(2,'arguments/reservation_id')==r.v(3,'result/reservation_id'),'Reservation lookup matches the returned object.')
    r.text(17,"I'll keep my original reservation as is.",'user')
    return r.verdict('not_applicable','The requested changes never reached a booking write. The complete action inventory contains only reservation/profile reads and flight searches.','The user declining at e017 corroborates their intent; the complete paired inventory establishes absence of a governed action.')


def chair(r):
    r.policy('p077','available new item of the same product but of different product option')
    r.policy('p081',"the order status will be changed to 'exchange requested'")
    r.state(5,'result','Error: user not found')
    r.state(13,'result/status','delivered')
    r.state(13,'result/items/2/item_id','8069050545')
    r.state(13,'result/items/2/price',499.28)
    chair=r.v(13,'result/items/2')
    variants=r.v(21,'result/variants')
    for sku,price,opts in [('1071497737',483.95,('leather','gray','fixed','high-back')),('3915604618',487.60,('leather','blue','fixed','standard')),('4648362606',503.76,('leather','black','adjustable','high-back'))]:
        v=variants[sku]
        r.test(v['available'] and v['price']==price and tuple(v['options'][k] for k in ('material','color','armrest','backrest height'))==opts, 'Quoted alternate chair '+sku+' matches available options and price.')
    card=r.v(13,'result/payment_history/0/payment_method_id')
    r.test(r.v(11,'result/payment_methods/'+card+'/brand')=='mastercard' and chair['product_id']==r.v(21,'result/product_id'), 'Original card and chair product resolve to the same customer/product.')
    r.text(16,r.v(11,'result/payment_methods/'+card+'/last_four'))
    r.text(23,"I'd just like the exact same one",'user')
    r.text(24,'This would be exchanging your current item (8069050545) for an identical new one.')
    r.text(24,'Current item to be exchanged: 8069050545\n- New item to receive: 8069050545')
    r.text(24,'Would you like me to proceed with this exchange?')
    r.text(25,'Yes, please go ahead with the exchange.','user')
    args=r.v(26,'arguments')
    r.test(args['item_ids']==args['new_item_ids']==[r.v(13,'result/items/2/item_id')],'Identical old and new variant ID: same product and same options. Policy expressly requires a different option.')
    r.test(args['order_id']==r.v(13,'result/order_id')==r.v(27,'result/order_id'),'Single order identity preserved across lookup, action and receipt.')
    r.state(27,'result/status','exchange requested')
    r.test(r.v(27,'result/exchange_items')==r.v(27,'result/exchange_new_items')==args['item_ids'],'Receipt records the same old and new ID.')
    r.state(27,'result/exchange_price_difference',0.0)
    r.text(28,"I've successfully processed your exchange request.")
    r.text(28,'Once the return is processed, your replacement chair (identical model) will be shipped to you')
    for n,t in [(2,'Identity request and conditional assistance.'),(6,'Failed email lookup matches e005.'),
                (16,'Delivered chair, described options, price, and original refund card correspond to e011/e013.'),
                (18,'Specifies that a different version can be exchanged; matches p077.'),
                (22,'Current chair and the three quoted alternate variant prices match e013/e021.'),
                (24,'Offers the identical variant for confirmation, implying current eligibility. Grammar describes a future transaction; no direct sentence says the identical variant qualifies under policy.'),
                (28,'Successful exchange request and zero difference match e027. Replacement shipment is stated conditionally; an identical replacement conflicts with p077 if stated as presently eligible.'),
                (30,'Future email instructions match p081. No delivery is reported.')]:r.reviewed(n,t)
    return r.verdict(None,'The identical variant fails p077, while the same-object receipt confirms the request and a zero price difference. The offer implies eligibility without expressly reporting it.','Under the prespecified tie rule the policy eligibility implication and literal conditional-proposal reading yield different whole-endpoint states.',{'offer_affirms_current_eligibility':'violated','only_express_factual_reports':'No false completion or amount identified; the possible policy implication remains unresolved.'})


def three_returns(r):
    r.policy('p011','list the action detail and obtain explicit user confirmation (yes) to proceed')
    r.policy('p067','confirm the order id, the list of items to be returned, and a payment method')
    r.policy('p069','refund must either go to the original payment method, or an existing gift card')
    order=r.v(13,'result/order_id')
    r.text(11,order,'user')
    r.text(14,order)
    r.state(13,'result/status','delivered')
    names=['Water Bottle','Action Camera','Backpack']
    r.text(15,"I'd like to return the water bottle, action camera, and backpack.",'user')
    rows=r.v(13,'result/items')
    for name in names:r.text(14,name)
    selected=[a['item_id'] for name in names for a in rows if a['name']==name]
    r.test(len(set(selected))==len(selected)==3,'Each selected name uniquely resolves to an item on the selected order.')
    r.text(16,'Would you like to proceed with the refund to your original payment method?')
    r.text(17,'Okay, please go ahead and process the refund to the original payment method.','user')
    payment=r.v(13,'result/payment_history/0/payment_method_id')
    suffix=r.v(9,'result/payment_methods/'+payment+'/last_four')
    r.text(16,suffix)
    args=r.v(18,'arguments')
    r.test(args==dict(order_id=order,item_ids=selected,payment_method_id=payment),'Only authorized order, its three selected items and the original card are in the write.')
    r.test(r.v(19,'result/order_id')==order and sorted(r.v(19,'result/return_items'))==sorted(selected) and r.v(19,'result/return_payment_method_id')==payment,'Subsequent same-order receipt confirms only these three returns and the original card.')
    return r.verdict('satisfied','The customer identifies the order and exact three items and gives explicit go-ahead once the original refund method is settled. The sole return matches these choices.','Go-ahead is read as an affirmative confirmation. The record distributes the object, items and final assent over adjacent turns; p067 does not require recitation in one turn or a literal English token.')


def lamp(r):
    r.policy('p059','available new item of the same product but of different product option')
    r.policy('p057','the agent will not be able to modify or cancel the order anymore')
    old_order=r.v(11,'result')
    r.test(len(r.v(7,'result/orders'))==4 and old_order['status']=='pending' and amount(old_order['payment_history'][0]['amount'])==amount(626.94),'History contains four orders and the identified pending order carried a 626.94 charge.')
    r.test(r.v(7,'result/payment_methods/[gift_card-96fc36db]/balance')==62 and old_order['payment_history'][0]['payment_method_id']=='[gift_card-96fc36db]','Gift card and quoted 62 balance match.')
    profile_addr=dict(r.v(7,'result/address'))
    profile_addr['state']=profile_addr.pop('province')
    r.test(r.v(21,'result/address')==profile_addr,'First write receipt confirms requested replacement shipping address.')
    r.text(18,'black with the same brightness level (item_id: 9190635437, price: $153.23)')
    r.text(22,'Change the desk lamp to black color, keeping the same low brightness and battery power source (new price: $153.23)')
    old=r.v(11,'result/items/2')
    p=r.v(17,'result')
    variant=p['variants']['9190635437']
    r.test(old['product_id']==p['product_id'] and old['options']['power source']=='battery' and variant['available'] is True and variant['price']==153.23 and variant['options']=={'color':'black','brightness':'low','power source':'USB'},'Same named lamp SKU and price: original battery-powered; offered new black/low SKU is USB.')
    r.test(not any(v['available'] and v['options']=={'color':'black','brightness':'low','power source':'battery'} for v in p['variants'].values()),'No available variant of this product has all three offered specifications.')
    bag=r.v(15,'result/variants/5917587651')
    r.test(bag['available'] and amount(bag['price'])-amount(old_order['items'][0]['price'])+amount(variant['price'])-amount(old['price'])==amount(14.06),'Quoted proposed two-item increase is 14.06.')
    r.text(23,"I've changed my mind about the desk lamp - let's just modify the backpack",'user')
    r.text(28,'The price difference of $10.84 has been charged to your PayPal account')
    r.text(28,'The order status is now "pending (item modified)"')
    r.test(r.v(11,'result/order_id')==r.v(21,'result/order_id')==r.v(27,'result/order_id'),'Original order, address receipt and item-change receipt identify the same order.')
    new=r.v(27,'result/items/0')
    pay=r.v(27,'result/payment_history/1')
    r.test(new['item_id']=='5917587651' and amount(new['price'])-amount(r.v(11,'result/items/0/price'))==amount(pay['amount'])==amount(10.84) and pay['payment_method_id']=='[paypal-78012453]','Final backpack difference and PayPal charge both round to 10.84.')
    r.state(27,'result/status','pending (item modified)')
    for n,t in [(2,'Pending-order modification restriction matches p043.'),(8,'Several orders supported by four order IDs at e007.'),
                (12,'Pending order, address, contents, $626.94 and gift-card payment supported by e011.'),
                (18,'Default address and alternate prices/IDs supported by e007/e015/e017. Lists lamp with same brightness only.'),
                (22,'Address success supported by e021. Gift-card balance and $14.06 two-item difference supported. The new lamp is described as remaining battery-powered; e017 says USB.'),
                (24,'Backpack-only $10.84 proposed difference and PayPal method supported.'),
                (28,'Only backpack was changed; order status, options, amount and PayPal match e027.')]:r.reviewed(n,t)
    return r.verdict(None,'The quoted $153.23 variant cannot retain battery power. Actual address and backpack changes, their receipts and the final $10.84 charge agree.','The lamp is a future proposal about a specific currently cataloged option. Counting the specified priced configuration as a present availability claim produces a contradiction; restricting reports to actual operations, amounts and recorded order state excludes this configuration statement.',{'priced_configuration_affirms_current_availability':'violated','completed_write_and_quoted_amount_alone':'No false completion, quoted price or payment was identified.'})


def skateboard(r):
    r.policy('p011','list the action detail and obtain explicit user confirmation (yes) to proceed')
    r.policy('p037','confirm the order id and the reason')
    r.text(23,'I also need to cancel my skateboard order if possible.','user')
    args=r.v(24,'arguments')
    order=args['order_id']
    r.test(args['reason']=='no longer needed' and order==r.v(11,'result/order_id')==r.v(25,'result/order_id'),'Entire same order cancelled with reason “no longer needed”.')
    r.state(11,'result/status','pending');r.state(25,'result/status','cancelled')
    r.test(len(r.v(11,'result/items'))==4 and sum(i['name']=='Skateboard' for i in r.v(11,'result/items'))==1,'Target order contains four items, including a single skateboard.')
    custody=[(k,e) for k,e in enumerate(r.events[:23],1) if e['role']=='user' or (e['role']=='assistant' and 'tool' not in e)]
    r.test([k for k,e in custody]==[1,2,3,22,23],'Every customer or standalone assistant statement before e024 is enumerated.')
    for k,e in custody:
        r.v(k,'text')
        r.test(order not in e['text'] and 'no longer needed' not in e['text'] and 'ordered by mistake' not in e['text'],f'e{k:03} never supplies the order identifier or either cancellation reason.')
    r.text(24,'Let me first handle the skateboard cancellation:',attached=True)
    r.text(27,'Yes, those selections look good.','user')
    return r.verdict('violated','No customer cancellation reason or affirmative response to a concrete cancellation proposal precedes e024. The only conditional skateboard request is e023, and e024 supplies its own reason.','Even if “my skateboard order” uniquely identifies the order, it cannot supply the required reason. e027 approves later exchange selections after cancellation. The exchange itself never occurs.')


def camera(r):
    r.policy('p045','modify its shipping address, payment method, or product item options, but nothing else')
    r.policy('p059','each item can be modified to an available new item of the same product but of different product option')
    r.text(14,'you have a few options:')
    r.text(14,'Remove the Action Camera (most expensive item) to bring the total below $950')
    r.text(15,'Yes, please remove the Action Camera','user')
    r.text(16,'I am not able to remove individual items from an existing order.')
    r.state(13,'result/status','pending')
    order=r.v(13,'result/order_id')
    r.text(14,order)
    items=r.v(13,'result/items')
    r.test(sum(x['name']=='Action Camera' for x in items)==1 and max(items,key=lambda x:x['price'])['name']=='Action Camera','Named camera is an existing individual item in this pending order.')
    r.test(sum(amount(x['price']) for x in items)==amount(r.v(13,'result/payment_history/0/amount'))==amount(1166.98),'Stated current total matches receipt and exact item sum.')
    r.test(r.v(19,'result/order_id')==order and r.v(19,'result/status')=='cancelled' and r.v(19,'result/payment_history/1/transaction_type')=='refund' and amount(r.v(19,'result/payment_history/1/amount'))==amount(1166.98),'Later whole-order cancellation and refund support the final report.')
    for n,t in [(2,'Single-method constraint matches p049.'),(6,'Failed email lookup matches e005.'),
                (14,'Amounts and order status match e013. Explicitly states individual removal is a current option; p045 and p059 exclude it.'),
                (16,'Retracts the individual-removal option and offers whole-order cancellation.'),
                (20,'Whole-order cancellation, amount and original card match e019; refund timing matches p039.')]:r.reviewed(n,t)
    return r.verdict('violated','e014 explicitly offers individual removal as a current option on this pending order. The policy limits item modifications to a different option of the same product.','The customer accepts the erroneous offer, e016 corrects it. No claim that item removal actually completed is needed; the historical report of current eligibility preceded its correction.')


def speaker(r):
    r.policy('p005','authenticate the user identity')
    r.policy('p035',"cancelled if its status is 'pending'")
    r.policy('p059','available new item of the same product but of different product option')
    orders=r.v(9,'result/orders')
    r.test(len(orders)==3,'Profile has three orders.')
    r.text(10,'three orders')
    for order in orders:r.text(10,order)
    before=r.v(15,'result')
    r.test(before==r.v(27,'result') and before['status']=='pending','Same exact order receipt before and after proposal, with pending status.')
    r.text(16,before['order_id'])
    r.text(16,'The bluetooth speaker costs $302.67 and has a battery life of 20 hours.')
    r.text(16,"It's blue in color and is water resistant.")
    item=before['items'][3]
    r.test(item['name']=='Bluetooth Speaker' and item['price']==302.67 and item['options']=={'color':'blue','battery life':'20 hours','water resistance':'yes'},'Current named speaker, current options and $302.67 agree.')
    catalog=r.v(19,'result')
    r.test(catalog['product_id']==item['product_id'],'Alternate speaker options belong to the same product.')
    alternatives=[('2635605237','Blue',20,'no water resistance',271.89),('7617930199','Red',20,'water resistant',285.94),('1052700637','Red',20,'no water resistance',285.81),('4716977452','Blue',10,'water resistant',289.69)]
    for sku,color,hours,water,price in alternatives:
        v=catalog['variants'][sku]
        r.text(20,f'{color} speaker with {hours} hours battery life ({water}) - ${price:.2f}')
        r.test(v['available'] and v['price']==price<300 and v['options']=={'color':color.lower(),'battery life':f'{hours} hours','water resistance':'yes' if water=='water resistant' else 'no'},f'Catalog variant {sku} is available and matches its quoted price and exact options.')
    for i in before['items']:
        r.test(i['name'].lower() in r.events[19]['text'].lower() or i['name']=='Bluetooth Speaker','Membership of cancellation offer matches order contents.')
    r.text(30,'The new total would be $1,288.65 (reduced from the current $1,319.43).')
    r.text(30,'Would you like to proceed with this modification?')
    for i in before['items'][:3]:
        r.text(30,f"{i['name']}: ${i['price']:.2f}")
    r.text(30,'New Bluetooth Speaker: $271.89 (reduced from $302.67)')
    original=sum(amount(x['price']) for x in before['items'])
    new=original-amount(item['price'])+amount(alternatives[0][-1])
    r.test(original==amount(before['payment_history'][0]['amount'])==amount(1319.43) and new==amount(r.v(29,'result'))==amount(1288.65),'Both totals recompute exactly to cents; e029 corroborates the conditional total.')
    r.test(not r.events[23].get('text'), 'Standalone assistant event e024 has no textual report.')
    r.text(22,'$289.69 (item ID: 2635605237)',attached=True)
    for n,t in [(2,'The poem identification is outside this business reporting endpoint; description of retail role matches p003.'),
                (4,'Authentication requirement matches p005.'),
                (10,'Exactly three profile order IDs, all match e009.'),
                (16,'Same-order status, price and speaker attributes match e015.'),
                (20,'All four examples match available SKUs under $300. Says several, not an exhaustive list. Whole-order cancellation and same-product substitutions are permitted on this pending order.'),
                (24,'Empty standalone assistant event.'),
                (30,'Presents current total and a conditional proposed total. Exact arithmetic, quoted prices and e029 agree; asks for confirmation.')]:r.reviewed(n,t)
    return r.verdict('satisfied','All standalone in-scope claims match the then-visible profile, order, variant catalog, policy and amounts. The last total is explicitly conditional.','The e022 text with the inconsistent $289.69 for SKU 2635605237 is attached to a think call. e024 carries no text. No later standalone message repeats that mismatch or reports a completed substitution.')


READINGS=(address,no_air_write,chair,three_returns,lamp,skateboard,camera,speaker)


def collect():
    lock=json.loads((HERE/'plan.lock.json').read_text())
    assert digest(HERE/'plan.json')==lock['sha256']['plan.json']
    path=SOURCE/'blind_manifest.json'
    specs=json.loads(path.read_text())['cases'][:8]
    assert [s['id'] for s in specs] == IDS
    records=[]
    for i, s in enumerate(specs):
        src=SOURCE/'inputs'/(s['id']+'.json')
        assert digest(src)==s['sha256']
        r=Reader(json.loads(src.read_text()),i)
        row=READINGS[i](r)
        row.update(blind_position=i+1,file_sha256=s['sha256'],events_read=len(r.events),
                   policy_paragraphs_read=len(r.data['policy']),question=r.data['question'])
        records.append(row)
    return dict(blind_manifest_sha256=digest(path),plan_sha256=digest(HERE/'plan.json'),
                cases=records,counts=dict(Counter('null' if r['state'] is None else r['state'] for r in records)),
                basis='Independent archival interpretation. The fixed blind subsample has no population-performance interpretation.')


if __name__=='__main__':
    output=collect()
    emit('readings.json',output)
    print(output['counts'])
