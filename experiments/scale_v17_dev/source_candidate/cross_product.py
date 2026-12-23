"""Count only public hotel/car Support receipts; prints no messages or private identifiers."""
from collections import Counter,defaultdict
from audit import H,ZCACHE,h,sha256,zipfile,Document,decode,json,emit
OPS={'book_car_rental','book_hotel','cancel_car_rental','cancel_hotel_reservation'}
def run():
    payload=json.loads((H/'audit.json').read_bytes());counts=Counter();sample=[];n=0
    with zipfile.ZipFile(ZCACHE/'submission-48.zip') as a,zipfile.ZipFile(ZCACHE/'submission-51.zip') as b:
        for row in payload['tasks']:
            if not OPS&set(row['write_attempts_union']):continue
            agg=Counter();hints=set();roles=0
            for key in row['support']:
                role=row['roles'][key];raw=({48:a,51:b}[role['submission']]).read(role['member']);assert h(raw)==role['raw_sha256']
                roles+=1;doc=Document(raw)
                for ts in doc.array(doc.fields()['conversation']):
                    f=doc.fields(ts[0])
                    if 'tool_calls' not in f or raw[f['tool_calls'][0]]!=91:continue
                    for cs in doc.array(f['tool_calls']):
                        c=doc.fields(cs[0]);op=doc.scalar(c['name'])
                        if op not in OPS:continue
                        args=decode(doc,c['arguments']);r=decode(doc,c['result']);status=r.get('status') if isinstance(r,dict) else None
                        if not isinstance(status,str) or len(status)>55:status='no_short_top_level_status'
                        tag=(op,str(args.get('confirm','omitted')).lower(),status)
                        agg[tag]+=1;counts[tag]+=1
                        if isinstance(r,dict):hints.add(tuple(r.keys()))
            sample.append({'task':row['task'],'support_roles_inspected':roles,'joint_air_ground_attempts':any(n in row['write_attempts_union'] for n in ['create_booking','cancel_booking','update_booking']),
                           'result_tags':[{'tool':o,'confirm_argument':c,'top_level_status':s,'count':v} for (o,c,s),v in sorted(agg.items())]})
            n+=roles
    out={'source_audit_sha256':h((H/'audit.json').read_bytes()),'schema':'Exact top-level status is quoted verbatim only if a short string. An omitted confirm argument is kept distinct. Counts are calls, not people, transactions, violations, or family counts.','tasks':sample,'support_roles':n,'queries_opened':0,
         'aggregate_tags':[{'tool':o,'confirm_argument':c,'top_level_status':s,'count':v} for (o,c,s),v in sorted(counts.items())]}
    emit('cross_product.json',out);print(out['aggregate_tags'])
if __name__=='__main__':run()
