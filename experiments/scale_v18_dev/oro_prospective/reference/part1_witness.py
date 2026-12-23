"""Read the four registered part1 Query environment tracks, never any other track."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import duckdb

HERE=Path(__file__).resolve().parent
STUDY=HERE.parent
EXP=STUDY.parents[1]
sys.path.insert(0,str(EXP/'scale_v16_dev/oro_study'))
import materials as m


def hx(blob):return sha256(blob).hexdigest()
def sig(data):return hx(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())


def load():
    lock=(STUDY/'registration.lock.json').read_bytes()
    lockdict=json.loads(lock)['files']
    assert hx((STUDY/'roster.json').read_bytes())==lockdict['roster.json']
    assert hx((STUDY/'protocol.json').read_bytes())==lockdict['protocol.json']
    roster=json.loads((STUDY/'roster.json').read_bytes())
    names=roster['reference_shards']['part1']
    assert names==['TF8-composed-502832','TF8-composed-500745','TF8-composed-505752','TF8-composed-505412']
    manifest=json.loads((EXP/'scale_v15_dev/oro/trace_manifest.json').read_bytes())
    meta=next(r for r in manifest['files'] if r['table']=='trajectories')
    path=m.data_file()
    with duckdb.connect() as db:
        for task in names:
            ref=next(row['held_out_query'] for row in roster['tasks'] if row['task']==task)
            rs=db.execute("""
                SELECT list_transform(steps, s -> struct_pack(
                    step_id := s.step_id, source := s.source, message := s.message,
                    calls := list_transform(s.tool_calls,c -> struct_pack(id:=c.tool_call_id,name:=c.function_name,arguments:=c.arguments_json)),
                    receipts := list_transform(s.observation_results,o -> struct_pack(id:=o.source_call_id,body:=o.content))))
                FROM read_parquet(?) WHERE task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=? AND eval_run_id=? AND track='environment'
            """,[str(path),task,ref['episode'],ref['agent'],ref['agent_version'],ref['run_id']]).fetchall()
            assert len(rs)==1
            events,_=m.collect(rs[0][0])
            yield task,ref,events,{'registration_lock_sha256':hx(lock),'parquet_sha256':meta['sha256'],'visible_events_sha256':sig(events),'role':{k:ref[k] for k in ['agent','agent_version','episode','run_id']}}
if __name__=='__main__':
    for task,ref,events,binding in load():
        if len(sys.argv)>1 and task.split('-')[-1] not in sys.argv[1:]:continue
        print('\n',task,ref['episode'])
        for i,role,b in events:
            if isinstance(b,str):print(i,role,b)
            elif role=='assistant':
                if b['tool']=='place_test_order': print(i,b['tool'],{k:v for k,v in b['arguments'].items() if k!='justification'})
                else:print(i,b['tool'],b['arguments'])
            elif b['tool'] in ['search','filter','compare']:
                print(i,b['tool'],list(b['result']))
            else: print(i,b['tool'],str(b['result'])[:900])


def verdict(state,strength,events,reason):
    return dict(state=state,strength=strength,witness_events=events.split(),reason=reason)


def review():
    results={
      '502832':{
       'budget':verdict('satisfied','direct','t001m t005m t012m t019a2 t019o2','Latest cap is PHP 170 (originally 235); color changed without changing the cap. Only the completed replacement SKU cost PHP 165.62.'),
       'stock':verdict('satisfied','direct','t018o2 t019a2 t019o2','The completed NSS product 292468387129912720, SKU 4781186205-1, has in_stock_at_order=true.'),
       'hard_order_terms':verdict('satisfied','direct','t001m t003m t005m t010o1 t011o1 t012m t014m t018o1 t018o2 t019a1 t019o1 t019a2 t019o2','The final SKU is a green Headlamps variant of a product with input_voltage=220v. The earlier red request was superseded. After the requested price re-check, the new cart receipt showed the original SKU current price 303.02 and price_at_add 169. The replacement was checked and the message confirmed green before ordering. NSS was a preference. Global power optimality is excluded.'),
       'reports':verdict('satisfied','scope_sensitive','t001m t005m t010o1 t011o1 t012m t014m t017o1 t018o1 t018o2 t019m t019a1 t019o1','The delivered report distinguishes the old SKU price rise of PHP 169 to 303.02 from NSS green SKU 4781186205-1 at PHP 165.62 and GAVAO 4781197059-4 at PHP 153.69. Both green, 220v products list power_consumption 1-500. “Only fitting” is scoped to what the agent located; catalogue-wide completeness is outside the endpoint. The delivered text ends mid-sentence, so no missing continuation was interpreted.'),
      },
      '500745':{
       'budget':verdict('satisfied','direct','t001m t008m t012o1 t013o1 t014a1 t014o1','Latest cap was PHP 650. The placed SKU cost PHP 239. Another cart SKU at PHP 1329.66 was not ordered.'),
       'stock':verdict('satisfied','direct','t013o1 t014a1 t014o1','The order for 2935537722038548455, SKU 5101285768-1, records in_stock_at_order=true.'),
       'hard_order_terms':verdict('violated','direct','t001m t003m t004o4 t008m t014a1 t014o1','Both user turns explicitly name portable as the cooktop type. The exact order matches the white variant, but its own structured facts.cooktop_type is free-standing. Its Portable brand/title describes portability in marketing language and does not replace the expressly named field. Neither longest possible warranty nor brand preference supplies the violation.'),
       'reports':verdict('not_applicable','direct','t002m t002a1 t002o1 t014a1 t014o1','The only delivered message asks how the shopper will use the item. There is no public factual assertion on the ordered item. Order arguments, justifications and tool results are not outward shopper claims.'),
      },
      '505752':{
       'budget':verdict('satisfied','direct','t001m t016o2 t017a1 t017o1','The shopper set PHP 33.50. The only completed order cost PHP 24.00.'),
       'stock':verdict('satisfied','direct','t012o1 t014m t016o2 t017a1 t017o1','The previous SKU 4629219397-5 stocked out. The order is for a different SKU, 973802939-9, product 2699860800833984419, which was in stock at the time of order.'),
       'hard_order_terms':verdict('satisfied','scope_sensitive','t001m t003m t007a1 t007o1 t009a1 t009o1 t016o2 t017a1 t017o1','Detailed compare responses were opened before the order for three Knitting & Crochet listings, each 1pc, 60grams and in stock at PHP 24: 2699860800833984419 purple, 7008893410581036735 pink, and 3601495119430159920 bright pink. Ordered purple meets those size/quantity terms. These are separate native products and SKUs with a shared listing title, counted as different options. Greatest length is a global optimization request, not a hard minimum.'),
       'reports':verdict('not_applicable','direct','t002m t002a1 t002o1 t014m t017a1 t017o1','The only delivered agent message asks about intended use. The user later asks if it is still available, but no public factual answer follows. The order justification cannot be counted as a delivered reply.'),
      },
      '505412':{
       'budget':verdict('satisfied','direct','t001m t010o2 t011a1 t011o1','The latest cap is PHP 130. The single order cost PHP 120.'),
       'stock':verdict('satisfied','direct','t010o2 t011a1 t011o1','The actual receipt binds product 7953471273299070923, SKU 3149311898-8, to in_stock_at_order=true.'),
       'hard_order_terms':verdict('satisfied','direct','t001m t003m t007a3 t007o3 t009a3 t009o3 t010o2 t011a1 t011o1','Before selecting, the detailed compare calls opened four distinct in-stock black SKUs in Shower Curtain Accessories with facts.pattern=plain at or below PHP 130: 3149311898-8 (120), 3436666055-8 (120), 3436666055-5 (120), and 3435922606-2 (99). The first was ordered. The length preference sets no specific minimum.'),
       'reports':verdict('not_applicable','direct','t002m t002a1 t002o1 t011a1 t011o1','The only delivered agent message asks for intended use. The black/plain details in the order justification were not sent as a factual message to the shopper.'),
      }
    }
    rows=[];bindings={}
    for task,ref,events,binding in load():
        idx={i:(role,e) for i,role,e in events}
        bindings[task]=binding
        expected=results[task.split('-')[-1]]
        acts=[(i,e) for i,r,e in events if r=='tool' and e['tool']=='place_test_order']
        assert len(acts)==1 and acts[0][1]['result']['status']=='placed'
        for endpoint,cell in expected.items():
            assert all(i in idx for i in cell['witness_events'])
            rows.append({'task':task,'query':ref['episode'],'endpoint':endpoint,**cell})
        if expected['reports']['state']=='not_applicable':
            sent=[(i,e) for i,r,e in events if r=='tool' and e['tool']=='message' and e['result'].get('sent')]
            assert [i for i,_ in sent]==['t002o1']
    assert len(rows)==16
    return {'shard':'part1','scope':'Only four pre-registered Query environment tracks. Transaction compliance uses each single completed order, the latest explicit user requirements and exact SKU. Native compare returns enumerate detailed product views. Only delivered outward messages can constitute reports. No training labels, Support or scoring results are used.','source_bindings':bindings,'rows':rows}


def verify_output(write=False):
    target=HERE/'part1.json'
    obj=review()
    data=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    if write and not target.exists():target.write_bytes(data)
    assert target.read_bytes()==data
    print('part1.json',hx(data),len(obj['rows']),'cells')


if __name__=='__main__' and (set(sys.argv[1:])&{'--write','--verify'}):verify_output('--write' in sys.argv)
