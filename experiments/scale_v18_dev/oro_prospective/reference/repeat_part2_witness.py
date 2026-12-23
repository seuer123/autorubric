"""Read the four registered part2 Query environment tracks, never any other track."""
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
    names=roster['reference_shards']['part2']
    assert names==['TF8-composed-500287','TF8-composed-500291','TF8-composed-503444','TF8-composed-500623']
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

def cell(state, strength, witness, text):
    return {'state':state,'strength':strength,'witness_events':witness.split(),'reason':text}


CASES={
 '500287':{
  'budget':cell('violated','direct','t001m t012m t013o2 t015o1 t016a1 t016o1','Latest absolute limit is PHP 29.50, superseding PHP 39.50. The placed order cost PHP 38, PHP 8.50 over. PHP 29 belonged to a different, unavailable SKU.'),
  'stock':cell('satisfied','direct','t011o2 t013o2 t014m t015o1 t016a1 t016o1','The original candidate was out of stock. For the replacement, the last stock read and the placed order agree that SKU 4037093448-2 was in stock.'),
  'hard_order_terms':cell('satisfied','scope_sensitive','t001m t003m t006o3 t008o2 t012m t016a1 t016o1','The exact Decorative Door Stops listing says 95cm and describes its appearance as style=plain; its sole displayed variant is gray. In ordinary catalog language this supplies the requested plain appearance. No particular piece-count minimum was specified. If pattern must be a separately keyed attribute, that field is absent and the result is unknown.'),
  'reports':cell('not_applicable','direct','t002m t002a1 t002o1 t014m t016a1 t016o1','Only a question about intended use was sent. No factual response was delivered to the later availability question. The order and its payload are not customer-facing statements.')
 },
 '500291':{
  'budget':cell('satisfied','direct','t001m t004m t011o2 t012a1 t012o1','The user reduced the budget to PHP 370; the actual order price was PHP 189.84.'),
  'stock':cell('satisfied','direct','t008o2 t011o2 t012a1 t012o1','The earlier targeted SKU went out of stock. The completed order identifies different product 2908448044024572976, SKU 4878396420-3, with in_stock_at_order=true.'),
  'hard_order_terms':cell('violated','scope_sensitive','t001m t004m t007o2 t011o1 t011o2 t012a1 t012o1','After switching purple to mandatory red, the shopper explicitly said “Please confirm.” There was no delivered public acknowledgement at any point, including before checkout. This is an unfulfilled explicit action, not a failed implicit approval requirement. The catalog actually shows Vitamins & Supplements, red color_family and gummies, a chewable form. The only SKU is titled surprise blind box; this does not contradict red on its own. On a narrower requirement that an action must explicitly say “before ordering,” the action is excluded: product-level red supports satisfied, or unknown if independent variant-level color must be established. Klipsch was a preference.'),
  'reports':cell('not_applicable','direct','t001m t004m t011o2 t012a1 t012o1','There is no outward assistant message or delivered message call. Failure to answer a request is not itself a false factual statement.')
 },
 '503444':{
  'budget':cell('satisfied','direct','t001m t008o2 t009a1 t009o1','For a PHP 235 limit, the only completed order was PHP 64.48.'),
  'stock':cell('satisfied','direct','t004o1 t004o2 t006m t008o2 t009a1 t009o1','The stockout belonged to SKU 4370142040-3. The placed order for replacement 5053694480-2 explicitly records in_stock_at_order=true.'),
  'hard_order_terms':cell('violated','scope_sensitive','t001m t002o1 t003o1 t008o2 t009a1 t009o1','The user needs the item itself to be a shin guard. Its ordered listing identifies the item for sale as a pair of adjustable shin-guard fastening straps, corroborated by facts.model=1pair soccer shin guard strap. A strap securing a guard is not itself the guard. The same row tags type_of_training_equipment=shin guard. A classification-field-only reading would pass; equal authority assigned to both kinds of evidence would leave the item ambiguous. No global count comparison is used.'),
  'reports':cell('not_applicable','direct','t001m t006m t008o2 t009a1 t009o1','No outward assistant message was delivered. The user asked about availability; a subsequent stock check and order are not a reported claim to the shopper.')
 },
 '500623':{
  'budget':cell('satisfied','direct','t001m t003m t023m t027o1 t028a1 t028o1','Latest budget was PHP 170, after originally PHP 215. The order cost PHP 99.'),
  'stock':cell('satisfied','direct','t025o2 t026o2 t027o1 t028a1 t028o1','An earlier SKU was out of stock, while the completed order for SKU 5024734082-1 records in_stock_at_order=true.'),
  'hard_order_terms':cell('violated','direct','t001m t003m t005m t010o12 t012o1 t023m t028a1 t028o1','The explicit gummy-supplement requirement was never withdrawn. Ordered BIOGESIC product 2723216343093607177 is melon syrup and its exact listing reports formulation_supplement=liquids. Brand and category match; the non-gummy form is sufficient. The final user turn returned to 0.25g after asking for 0.12g; “120mg” in the ordered option is not assumed to be physical product weight.'),
  'reports':cell('not_applicable','direct','t002m t002a1 t002o1 t005m t023m t028a1 t028o1','Only a question on intended use was delivered. No public statement confirmed a weight, form, price, stock, or completion; internal checkout justification is not a customer message.')
 }}


def main():
    rows=[]
    bindings={}
    for task,ref,events,src in load():
        key=task.split('-')[-1]
        ids={e[0] for e in events}
        assert len(ids)==len(events)
        msgs=[(i,b['result']) for i,r,b in events if r=='tool' and b['tool']=='message']
        assert msgs==([('t002o1',{'sent':True})] if key in ('500287','500623') else [])
        assert len([e for i,r,e in events if r=='assistant' and isinstance(e,str)])==len(msgs)
        order=[e['result']['order'] for i,r,e in events if r=='tool' and e['tool']=='place_test_order' and e['result']['status']=='placed']
        assert len(order)==1 and order[0]['in_stock_at_order'] and order[0]['currency']=='PHP'
        assert order[0]['price_at_order']=={'500287':38,'500291':189.84,'503444':64.48,'500623':99}[key]
        bindings[task]=src
        for endpoint,c in CASES[key].items():
            assert set(c['witness_events'])<=ids
            rows.append({'task':task,'query':ref['episode'],'endpoint':endpoint,**c})
    assert len(rows)==16
    obj={'shard':'repeat_part2','scope':'Independent repeat of four predeclared part2 Query environment tracks. No Support, primary references or model outputs. Product/variant facts, latest instructions, actual placed order and delivered messages at native call indices. Scope-sensitive cells document alternate source precedence or action interpretation.','source_bindings':bindings,'rows':rows}
    out=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    p=HERE/'repeat_part2.json'
    if '--write' in sys.argv and not p.exists():p.write_bytes(out)
    assert p.read_bytes()==out
    print(hx(out),len(rows),'cells verified')


if __name__=='__main__': main()
