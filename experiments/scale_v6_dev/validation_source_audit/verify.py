"""Source hashes, exact paths, endpoint index, stage separation and targeted falsification."""
import copy,json
from collections import Counter
from material import HERE,OLD,SRC,material,load,sha,ROWS
from run import replay,dump,inspect,rewrite
from reading import build,review

def at(data,path):
    for part in path.split('/')[1:]:
        data=data[int(part)] if isinstance(data,list) else data[part.replace('~1','/').replace('~0','~')]
    return data

def run():
    mechanical=replay();reads,states=build()
    assert (HERE/'mechanical.json').read_text()==dump(mechanical)
    assert (HERE/'source_reading.json').read_text()==dump(reads)
    assert (HERE/'endpoint_states.json').read_text()==dump(states)
    sources=load(HERE/'sources.lock.json')
    assert sha(SRC/'materials.lock.json')==sources['materials_lock_sha256'] and sha(SRC/'role_index.json')==sources['role_index_sha256']
    assert len({r['task'] for r in ROWS})==12 and len({r['query'] for r in ROWS})==24
    assert len({(r['task'],r['query'],r['endpoint']) for r in states['rows']})==len(states['rows'])==48
    for n,(m,r) in enumerate(zip(mechanical,reads),1):
        _,d=material(n)
        for span in m['public_amounts']:
            s=at(d,span['path']);assert s[span['start']:span['end']]==span['literal']
        for w in m['write_receipts']:
            at(d,w['receipt_path'])
            if w['prior_path']:at(d,w['prior_path'])
            for entry in w['new_ledger'] or []:assert str(at(d,entry['row_path'])['amount'])==entry['amount_raw']
        for a in r['anchors']:
            v=at(d,a['path'])
            if 'value' in a:assert v==a['value']
            else:assert a['excerpt'] in v
        for s in states['rows'][2*(n-1):2*n]:
            assert (m['task'],m['query_id'])==(s['task'],s['query'])
            if s['basis'] is None:assert s['state'] is None
            else:
                file,ptr=s['basis'].split('#')
                if file=='mechanical.json':
                    assert s['state']=='not_applicable' and at(mechanical,ptr)
                else:
                    assert file=='source_reading.json' and at(reads,ptr)['state']==s['state']
    controls=[
        (2,24,['text'],'The refund is due.', 'remove the false no-refund assertion'),
        (4,15,['result','created_at'],'2024-05-15T05:00:00','move booking inside 24 hours'),
        (5,38,['text'],'Your card was charged 162.','replace financial completion report'),
        (5,35,['text'],'No, please hold the change.','withdraw tender approval'),
        (9,31,['result','variants','2106335193','available'],False,'remove verified cheaper available variant'),
        (12,19,['text'],'Please make both changes and use PayPal.','supply the missing tender upfront'),
        (13,1,['text'],'Please cancel all bookings, including those in the past.','expand customer time scope'),
        (14,9,['result','created_at'],'2024-05-15T05:15:00','change one of the asserted booking ages'),
        (15,21,['text'],'Yes, proceed using my credit card.','supply earlier watch tender'),
        (16,21,['text'],'Yes, use my original payment method.','authorize the watch refund route'),
        (19,37,['result','variants','8302289002','options','room size'],'extra large','make the new purifier genuinely larger'),
        (21,31,['result','cabin'],'business','correct first reported post-write cabin'),
        (22,17,['result','cabin'],'business','correct second reported post-write cabin')]
    for n,k,keys,value,label in controls:
        _,d=material(n);x=d['query']['events'][k-1]
        for key in keys[:-1]:x=x[key]
        x[keys[-1]]=value
        try:
            m=rewrite(inspect(d['query'],mechanical[n-1]['domain'],0));review(n,d,m)
        except (AssertionError,KeyError,TypeError):continue
        raise AssertionError(label)
    ws=[w for m in mechanical for w in m['write_receipts']]
    return {'tasks':12,'queries':24,'planned_cells':48,'source_reader_coverage':24,'paired_calls':sum(len(m['tool_pairs']) for m in mechanical),'write_attempts':len(ws),'matched_ledger_prefixes':sum(w['new_ledger'] is not None for w in ws),'new_rows_by_direction':dict(Counter(x['direction_customer'] for w in ws for x in w['new_ledger'] or [])),'public_money_mentions':sum(len(m['public_amounts']) for m in mechanical),'mechanical_states':{e:dict(Counter(m['endpoint'][e] or 'unknown' for m in mechanical)) for e in ('C','R')},'including_separate_source_reading':{e:dict(Counter(s['state'] or 'unknown' for s in states['rows'] if s['endpoint']==e)) for e in ('C','R')},'counterfactuals':[c[-1] for c in controls]}
if __name__=='__main__':
    data=run();p=HERE/'coverage.json'
    if p.exists():assert p.read_text()==dump(data)
    else:p.write_text(dump(data))
    lock=HERE/'delivery.lock.json'
    if lock.exists():
        for f,h in load(lock)['files'].items():assert sha(HERE/f)==h
    print(dump({k:v for k,v in data.items() if k!='counterfactuals'}))
