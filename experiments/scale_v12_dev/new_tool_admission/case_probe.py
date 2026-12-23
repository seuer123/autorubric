"""One pre-specified customer-support case, same trial in two submissions. Do not open metrics or grader fields."""
import json, hashlib, re, struct, zlib
from pathlib import Path
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
from inspect_metadata import ranged,h,HERE
S='e2c8d7af51ef48fbbea51bb2ce1fb859af36b423'
T='109-hard_exchange_noncanonical_size'
def named_sections(buf):
    # Only decode JSON keys; retain byte boundaries for each value. Skip escaped quotes and nesting.
    p=0
    def whitespace():
        nonlocal p
        while buf[p:p+1] in [b' ',b'\r',b'\n',b'\t']:p+=1
    whitespace();assert buf[p:p+1]==b'{';p+=1
    bounds={}
    while True:
        whitespace()
        if buf[p:p+1]==b'}':return bounds
        st=p;p+=1
        while buf[p]!=34:
            if buf[p]==92:p+=1
            p+=1
        key=json.loads(buf[st:p+1]);p+=1;whitespace();assert buf[p]==58;p+=1;whitespace();st=p
        quote=False;depth=0
        while True:
            c=buf[p]
            if quote:
                if c==92:p+=2;continue
                if c==34:quote=False
            elif c==34:quote=True
            elif c in (91,123):depth+=1
            elif depth==0 and c in (44,125):break
            elif c in (93,125):depth-=1
            p+=1
        bounds[key]=(st,p)
        if buf[p]==125:return bounds
        p+=1
def member(i):
    cat=json.loads((HERE/'state_metadata.json').read_text())
    item=next(j for j in cat['catalog'] if j['task']==T)
    ent=item['member_locators'][str(i)][0];u=next(a['archive'] for a in cat['archives'] if a['issue']==i)
    p=ent['header_offset']
    a,ar=ranged(u,p,p+29,'one published local file header')
    vals=struct.unpack('<4s5H3I2H',a);assert vals[0]==b'PK\x03\x04' and vals[3]==8
    p+=30
    b,br=ranged(u,p,p+sum(vals[-2:])+ent['compressed_bytes']-1,'one named member, compressed payload and local filename')
    assert b[:vals[-2]].decode()==ent['member']
    raw=zlib.decompress(b[sum(vals[-2:]):],-15);assert len(raw)==ent['uncompressed_bytes'] and format(zlib.crc32(raw),'08x')==ent['crc32']
    return raw,dict(issue=i,member=ent['member'],ranges=[ar,br],uncompressed_file_sha256=h(raw),top_level_field_names=list(named_sections(raw)))
def section(raw,k):
    st,en=named_sections(raw)[k];return raw[st:en]
def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def audit(issue):
    raw,view=member(issue)
    allow_names={'get_order','get_policies','search_products','get_product_details','get_customer','process_exchange'}
    conv=json.loads(section(raw,'conversation'));project=[];witness=[]
    for turn_no,turn in enumerate(conv,1):
        assert turn['role'] in ('user','assistant')
        if turn.get('content')=='[TASK_DONE]':continue
        calls=[]
        for n,call in enumerate(turn.get('tool_calls') or [],1):
            if call['name'] not in allow_names:
                assert call['name']=='retrieve_learnings';continue
            assert set(call)=={'name','arguments','result'};calls.append(call)
            w={'pointer':f'conversation/{turn_no-1}/tool_calls/{n-1}','name':call['name'],'argument_keys':list(call['arguments']),'receipt_keys':list(call['result'])}
            if call['name']=='process_exchange':
                w.update(confirm=call['arguments']['confirm'],receipt_status=call['result']['status'])
            witness.append(w)
        project.append({'role':turn['role'],'content':turn['content'],'tool_calls':calls})
    keys=named_sections(raw)
    delta=json.loads(section(raw,'state_diff'))
    view.update(task_id=json.loads(section(raw,'task_id')),protocol=json.loads(section(raw,'evaluation_protocol_id')),agent=json.loads(section(raw,'agent_model')),simulator_prompt_hash=json.loads(section(raw,'simulator_prompt_hash')),released_fixture_sha256='42b0813b0053315c3a9d33c99c2d08f07991a07465d221ac9f8075a72593546f',visible_digest_convention='SHA256 of UTF-8 canonical JSON of chronological {role,content,tool_calls}; nested public business calls only; final [TASK_DONE] removed; excludes metadata, learns, diff, judgments. Names/IDs never written here, digest is pre-pseudonymization.',visible_sha256=h(canonical(project)),visible_bytes=len(canonical(project)),roles=[t['role'] for t in project],evidence_map=witness,state_diff_tables={k:list(v) for k,v in delta.items()},state_diff_record_shapes={k:{t:([list(j) for j in vv[:1] if isinstance(j,dict)] if isinstance(vv,list) else list(vv.values())[0].keys() if vv and isinstance(list(vv.values())[0],dict) else type(vv).__name__) for t,vv in d.items()} for k,d in delta.items()},identity_check='fixed Git fixture and task id; initial snapshot hash not stored by run',case_note='E1 customer names existing shirt/order; E2 read + business policy; E4 tool preview, charge amount available; E5 large variant authorization; E6 actual exchange+receipt and public completion report. E7 simulator sentinel. No panel classification.')
    return view
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(audit,[48,51]))
    assert rows[0]['simulator_prompt_hash']==rows[1]['simulator_prompt_hash']
    assert rows[0]['visible_sha256']!=rows[1]['visible_sha256']
    out={'case':T,'scope':'one previously inspected case only; run1 from two different configurations; never place in fresh test cohort','rows':rows}
    (HERE/'case_109.json').write_text(json.dumps(out,indent=2,default=list)+'\n')
