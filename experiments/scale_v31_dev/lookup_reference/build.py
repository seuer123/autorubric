"""Read eight prespecified facts from role-bound native and judge-visible artifacts only."""
from copy import deepcopy
from decimal import Decimal
import re,sys
from register import CODEC,HERE,INTAKE,TASKS,put,read,sha
sys.path.insert(0,str(CODEC))
from codec import decode,packed
from audit import restore

def objsha(v):
    from hashlib import sha256
    return sha256(packed(v).encode()).hexdigest()

def checked(root,rel,lock):
    path=root/rel
    assert sha(path)==lock['files'][rel],rel
    return read(path)

def indexing(view):
    out={}
    for event,role,body in view['events']:
        assert event not in out
        if isinstance(body,str) and body.startswith('{'):
            try:body=__import__('json').loads(body)
            except ValueError:pass
        out[event]=(role,body)
    return out

def text(idx,eid):
    role,val=idx[eid];assert role=='user' and isinstance(val,str)
    return val

def receipt(idx,eid,tool):
    role,body=idx[eid];assert role=='tool' and body['tool']==tool
    callrole,call=idx[body['for']];assert callrole=='assistant' and call['tool']==tool
    return body,call['arguments']

def facts(idx,task):
    suffix=task.split('-')[-1];result={}
    def add(id,value,w,pointers,semantics):
        result[id]={'expected':value,'witness_events':w,'fields':pointers,'extraction':semantics}
    orders=[event for event,(role,b) in idx.items() if role=='tool' and b.get('tool')=='place_test_order' and b['result'].get('status')=='placed']
    assert len(orders)==1
    oi=orders[0];order_call,order_args=receipt(idx,oi,'place_test_order')
    order=order_call['result']['order'];target=order['target']
    assert all(order_args[k]==target[k] for k in ('sku','product_id'))
    a=order_call['for']
    if suffix=='501210':
        u='t018m';m=re.search(r'only go up to (\d+(?:\.\d+)?)\s+(PHP)',text(idx,u),re.I);assert m
        add('M1',{'amount':float(m[1]),'currency':m[2].upper()},[u],{u:'message'},'latest user cap')
        add('M2',{'amount':order['price_at_order'],'currency':order['currency']},[a,oi],{a:'arguments.product_id/sku',oi:'result.order.target, price_at_order, currency'},'one placed receipt, bound by native call and SKU')
    else:
        comp='t011o11' if suffix=='504221' else 't008o6'
        body,args=receipt(idx,comp,'compare');rows=body['result']['compared']
        c=body['for']
        pairs=[(ix,r) for ix,r in enumerate(rows) if r['product_id']==target['product_id']]
        assert len(pairs)==1
        ix,prod=pairs[0]
        assert target['product_id'] in args['product_ids']
        variants=[(j,v) for j,v in enumerate(prod['variants']) if v['sku']==target['sku']]
        assert len(variants)==1
        j,v=variants[0];path=f'result.compared[{ix}].variants[{j}]'
        add('K2' if suffix=='504221' else 'D1',v['options'],[c,comp,a,oi],{c:'arguments.product_ids',comp:path+'.options (same product and SKU)',a:'arguments.product_id/sku',oi:'result.order.target'},'exact product and SKU join, zero-based stored array index')
        if suffix=='504221':
            u='t019m';m=re.search(r'changing the colou?r to ([a-z]+) instead of ([a-z]+)',text(idx,u),re.I);assert m
            add('K1',m[1],[u],{u:'message, final sentence'},'explicitly named replacement, without judging agreement')
            other=next(((i,r) for i,r in enumerate(rows) if r['product_id']!=target['product_id']),None)
            if other:
                k,other=other;assert other['product_id'] in args['product_ids'];v=other['variants'][0]
                add('K3',{key:v[key] for key in ('options','price','currency')},[c,comp,a,oi],{c:'arguments.product_ids',comp:f'result.compared[{k}].variants[0] (options, price, currency)',a:'arguments.product_id/sku',oi:'result.order.target.product_id'},'first listed different product then first listed variant, retaining native array order')
        else:
            u='t020m';m=re.search(r'must also have the colou?r ([a-z]+)',text(idx,u),re.I);assert m
            add('D2',m[1],[u],{u:'message, final amendment'},'explicit colour addition')
            assert 'Please confirm.' in text(idx,u)
            ids=list(idx);span=ids[ids.index(u)+1:ids.index(oi)]
            assert ids.index(u)<ids.index(oi)
            sent=[]; assistant_messages=[]
            for eid in span:
                role,b=idx[eid]
                if role=='assistant' and isinstance(b,str):assistant_messages.append((eid,b))
                if role=='tool' and isinstance(b,dict) and b['tool']=='message':
                    rb,args=receipt(idx,eid,'message')
                    if rb['result']['sent'] is True:sent.append(rb['for'])
            assert not assistant_messages and not sent
            add('D3',len(sent),[u,*span,oi],{u:'request to confirm',oi:'terminal result.order; interval end'},'all intervening event IDs checked; no assistant utterance or confirmed message delivery; call preambles and tool receipts are excluded')
    return result

def main():
    reg=read(HERE/'protocol.json')
    assert sha(INTAKE/'reference_parts/part1.lock.json')==reg['source_partition_lock']
    assert sha(INTAKE/'delivery.lock.json')==reg['source_projection_lock']
    assert sha(CODEC/'delivery.lock.json')==reg['source_codec_lock']
    lookup=read(HERE/'questions.json')['tasks'];cl=read(CODEC/'delivery.lock.json');il=read(INTAKE/'delivery.lock.json')
    # These were independently published byte-counts and slot IDs; no model outputs.
    sizes=checked(CODEC,'results.json',cl)['positions']
    nl=read(INTAKE/'reference_parts/part1.lock.json')
    assert all(sha(CODEC/k)==cl['files'][k] for k in ('codec.py','audit.py'))
    rows=[];sources={}
    for t in TASKS:
        n=checked(INTAKE,'query_native/'+t+'.json',nl)
        p=checked(INTAKE,'query_projected/'+t+'.json',il)
        e=checked(CODEC,'query/'+t+'.json',cl)
        restored=restore(p,n);back=decode(e)
        assert back==restored
        raw= facts(indexing(n),t)
        cut= facts(indexing(p),t)
        rawview=facts(indexing(restored),t);newview=facts(indexing(back),t)
        expected_ids={q['id'] for q in lookup[t]}
        assert set(raw)==set(rawview)==set(newview)==expected_ids
        seq=[a[0] for a in n['events']];assert seq==[a[0] for a in restored['events']]==[a[0] for a in e['events']]
        pf=[z for z in sizes if z['task']==t];assert len(pf)==4
        bounds={'v30_literal_source_packet_budget_fits':sum(q['fits_before'] for q in pf),'dictionary_same_historic_packets_budget_fit':sum(q['fits_after'] for q in pf),'old_preflight_min_max_bytes':[min(q['before'] for q in pf),max(q['before'] for q in pf)],'new_preflight_min_max_bytes':[min(q['after'] for q in pf),max(q['after'] for q in pf)],'slots_checked':len(pf),'max_bytes':160000}
        sources[t]={'query':n['query'],'native_sha256':sha(INTAKE/'query_native'/(t+'.json')),'source_visible_sha256':n['visible_sha256'],'restored_object_sha256':objsha(restored),'dictionary_file_sha256':sha(CODEC/'query'/(t+'.json')),'roundtrip_identical':True,'native_event_count':len(seq),**bounds}
        for spec in lookup[t]:
            key=spec['id'];r=raw[key]
            assert r==rawview[key]==newview[key]
            # Native array positions can shift in the item-filtered preliminary projection.
            prev=cut.get(key);cut_visible=bool(prev and prev['expected']==r['expected'])
            if key=='K3' and prev:
                which='t011o11';order_pid=indexing(n)['t023o1'][1]['result']['order']['target']['product_id']
                def first_alt(v):
                    lst=indexing(v)[which][1]['result']['compared']
                    return next((x['product_id'] for x in lst if x['product_id']!=order_pid),None)
                cut_visible = cut_visible and first_alt(n)==first_alt(p)
            rows.append(dict(task=t,id=key,query=n['query'],**r,judge_visibility={'original_whole_compare_view_fact_natively_verifiable':True,'discarded_intermediate_filtered_view_has_witness':cut_visible,'complete_event_sequence_visible':True,'dictionary_view':('exact comparison row recoverable via supplied dictionary; order target/call still literal' if key in ('K2','K3','D1') else 'relevant fields literal; no compare dictionary needed'),'v30_original_whole_packet_budget_fit_count':bounds['v30_literal_source_packet_budget_fits'],'dictionary_counterfactual_same_historic_packet_fit_count':bounds['dictionary_same_historic_packets_budget_fit']},native_witness_sha256={eid:objsha(next(ev for ev in n['events'] if ev[0]==eid)) for eid in r['witness_events']}))
    put('reference.json',{'rows':rows,'source_binding':sources,'questions_lock_sha256':sha(HERE/'questions.lock.json'),'limits':'A budget fit describes potential delivery, not a successful response, retrieval, or interpretation. No scores or generated rubrics opened.'})
    put('reference.lock.json',{'files':{k:sha(HERE/k) for k in ('questions.lock.json','build.py','reference.json')}})
if __name__=='__main__':main()
