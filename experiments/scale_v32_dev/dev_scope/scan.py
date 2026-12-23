"""Project only visible user turns plus communication and order events on 30 registered Query rows."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json,re,sys
from register import HERE,EXP,paths,read,sha,write
V30=EXP/'scale_v30_dev/oro_intake'
def project(events):
    result=[]
    for e,r,x in events:
        if r=='user' or r=='assistant' and isinstance(x,str):result.append([e,r,x]);continue
        op=x.get('tool') if isinstance(x,dict) else None
        if op not in ('message','place_test_order','decline','decline_order','end_task'):continue
        if r=='assistant':
            body=x['arguments']
            result.append([e,'call_'+op,body if op=='message' else {k:body[k] for k in ('product_id','sku') if isinstance(body,dict) and k in body}])
        elif r=='tool':
            body=x['result'];result.append([e,'receipt_'+op,{'for':x['for'],'outcome':{k:body[k] for k in ('sent','status','declined') if isinstance(body,dict) and k in body},'result_type':type(body).__name__}])
    return result
def inspect(v30first):
    group=read(HERE/'registered_queries.json');protocol=read(HERE/'screening_protocol.json');parent=read(HERE/'registration.lock.json')
    for n,h in parent['files'].items():assert sha(HERE/n)==h
    official=read(EXP/'scale_v32_dev/controls/protocol.json')
    write('endpoint_binding.json',{'public_endpoint':official['public_endpoint'],'decision':official['decision'],'source_sha256':sha(EXP/'scale_v32_dev/controls/protocol.json'),'timing':'Shared public endpoint linked before batch classification. Retrieval-screen terms remain a broad lexical net only.'})
    out={}
    def record(row,events,binding):
        stripped=project(events)
        hits={k:[eid for eid,role,value in stripped if role=='user' and re.search(pattern,value,re.I)] for k,pattern in protocol['literal_patterns'].items()}
        user=[eid for eid,role,value in stripped if role=='user'];assert user
        out[row['task']]={'cohort':row['cohort'],'query':row['query']['episode'],'events':stripped,'native_event_ids':[x[0] for x in events],'matches':hits,'postinitial_user_ids':user[1:],'source':binding}
    if v30first:
        lock=read(V30/'delivery.lock.json')
        for r in group:
            if r['cohort']!='v30':continue
            rel=f"query_native/{r['task']}.json";source=V30/rel;assert sha(source)==lock['files'][rel];q=read(source);assert q['query']==r['query']['episode'] and q['task']==r['task']
            record(r,q['events'],{'file':str(source.relative_to(EXP)),'sha256':sha(source),'native_archive_sha256':q['source']['archive_sha256']})
    else:
        # Load the frozen v18 reader by its canonical directory; registered identities are the only SQL parameters.
        from importlib.util import spec_from_file_location,module_from_spec
        regspec=spec_from_file_location('register',EXP/'scale_v18_dev/oro_prospective/register.py');orig=module_from_spec(regspec);regspec.loader.exec_module(orig);sys.modules['register']=orig
        v30spec=spec_from_file_location('v30_q',V30/'query_materials.py');v30=module_from_spec(v30spec);v30spec.loader.exec_module(v30)
        src=v30.src;archive=src.assets()['trajectories'];digest=sha(archive)
        with src.duckdb.connect() as db:
            for r in group:
                if r['cohort']=='v30':continue
                ev,_=src.native(db,archive,r['task'],r['query']);record(r,ev,{'native_archive_sha256':digest,'row_identity':r['query']})
    return out
if __name__=='__main__':
    phase=sys.argv[1];out=inspect(phase=='v30');write(phase+'_witness.json',out)
    for t,data in out.items():
        print('\n',t,data['cohort'])
        for e,role,x in data['events']:
            if role=='user' or role.startswith('call_message'):print(e,role,x)
            elif role=='assistant':print(e,role,x)
            elif role in ('receipt_message','receipt_place_test_order','receipt_decline','receipt_decline_order'):print(e,role,x)
