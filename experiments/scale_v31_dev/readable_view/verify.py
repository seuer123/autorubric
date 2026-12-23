"""Validate source anchoring, exact reconstruction, native compare scope and unmodified worker overhead."""
from hashlib import sha256
from pathlib import Path
import json
from measure import HERE, ROOT, INTAKE, TASKS, read, digest, restore, main, objhash
from tables import transform, restore as unpack, size, wire

def codec_cases():
    # Exercise search/compare IDs, dots in source keys, changing facts/key order and variants for one product,
    # typed numerical/boolean/null values, repeated complete rows and natural strings that resemble old codes.
    facts1={'a.b':'repeat long label','x~1':-2,'new':False}
    facts2={'new':None,'a.b':'repeat long label','x~1':'text'}
    p1={'product_id':'toy-A','facts':facts1,'variants':[{'sku':'K','price':1.5,'stock':True}],'title':'~101'}
    p2={'facts':facts2,'product_id':'toy-A','variants':[{'stock':False,'price':1.75,'sku':'K'}],'title':'~101'}
    data=[['t000m','user','Toy comparison'],['t001a0','assistant',wire({'tool':'compare','arguments':{'product_ids':['toy-A','other']}})],['t001o0','tool',wire({'for':'t001a0','result':{'compared':[p1,p2,p1]},'tool':'compare'})],['t002m','assistant','The exact state needs checking.']]
    new=transform({'id':'one','events':data})
    assert wire(unpack(new))==wire({'id':'one','events':data})
    assert wire(new)==wire(transform({'id':'one','events':data}))

def prompt_size(packet):
    core={k:v for k,v in packet.items() if k!='instruction'}
    return len((packet['instruction']+'\n<protocol_data>\n'+wire(core)+'\n</protocol_data>').encode())

def verify(tasks_to_check=TASKS, results_file='results.json'):
    tasks_to_check=list(tasks_to_check)
    codec_cases()
    slots,tasks=main(tasks_to_check);published=read(HERE/results_file)
    assert slots==published['positions'] and tasks==published['tasks'] and published['fully_fits']==sum(r['v31_readable']<=r['cap'] for r in slots)
    stage=read(ROOT/'scoring.lock.json')['files']
    def anchored(p):assert stage[str(p.relative_to(ROOT.parents[1]))]==digest(p)
    anchor=ROOT/'score_index.json';anchored(anchor)
    idx={(r['task'],r['arm']):r for r in read(anchor) if r['task'] in tasks_to_check}
    out=[]
    for task in tasks_to_check:
        native=read(INTAKE/f'query_native/{task}.json');old=restore(read(INTAKE/f'query_projected/{task}.json'),native)
        new=read(HERE/f'query/{task}.json');back=unpack(new)
        assert wire(old).encode()==wire(back).encode()
        assert [s[0] for s in native['events']]==[s[0] for s in new['events']]
        by_id={s[0]:s for s in back['events']};receipt_count=0;row_count=0
        for eid,actor,raw in native['events']:
            if actor=='tool' and raw['tool']=='compare' and isinstance(raw['result'],dict) and 'compared' in raw['result']:
                rec=json.loads(by_id[eid][2]);assert rec['for']==raw['for']
                # Upstream canonical packet and native JSON can store object keys in different orders.
                # The parsed receipt must agree with the source, and the separate exact old-byte check binds its canonical order.
                assert rec['result']['compared']==raw['result']['compared']
                receipt_count+=1;row_count+=len(rec['result']['compared'])
        for original in (r for r in slots if r['task']==task):
            sid=idx[task,original['arm']]['score_id'];p=ROOT/f'preflight/score/{sid}.json';anchored(p)
            pf=read(p);assert pf['status']==('oversize' if pf['prompt_utf8_bytes']>pf['limit_bytes'] else 'eligible') and original['before']==pf['prompt_utf8_bytes']
            assert original['v31_readable']==pf['prompt_utf8_bytes']-size(old)+size(new)
            actual=ROOT/f'score_inputs/{sid}.json'
            if actual.exists():
                anchored(actual);packet=read(actual)
                assert wire(packet['queries'])==wire([old]) and prompt_size(packet)==original['before']
                assert prompt_size({**packet,'queries':[new]})==original['v31_readable']
            else:assert original['before']>original['cap']
        out.append({'task':task,'events':len(back['events']),'verified_compare_receipts':receipt_count,'verified_native_rows':row_count,'roundtrip_same':True})
    delivery=HERE/'delivery.lock.json'
    if delivery.exists():
        for n,h in read(delivery)['files'].items():assert digest(HERE/n)==h,n
    return out
if __name__=='__main__':print(json.dumps(verify(),ensure_ascii=False))
