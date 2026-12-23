"""Inspect the alternative support-source catalog. No member log or model output is opened."""
from pathlib import Path
import ast,json,re,sys
HERE=Path(__file__).resolve().parent; EXP=HERE.parents[1]
sys.path.insert(0,str(EXP/'scale_v27_dev/appworld_scope'))
from public_fields import constants,central,D,get
CORE='0a749f16da0c516811fe58e59ec9e2217560f54d'
LB='e903f4aa1c0d34856219a042cb7990b556410373'
P='experiments/outputs/ipfuncall_gpt4turbo_test_challenge/leaderboard.bundle'
ROOT='https://raw.githubusercontent.com/StonyBrookNLP/'
def run():
    rel='experiments/code/plain/agents/function_calling_agent.py'
    core=ROOT+'appworld/'+CORE+'/'
    cfg='experiments/configs/ipfuncall_gpt4turbo_test_challenge.jsonnet'
    conf=get(core+cfg,30000);assert b'function_calling_agent' in conf and b'gpt-4-turbo-2024-04-09' in conf
    code=get(core+rel,35000);lines=code.decode().splitlines()
    found=[i+1 for i,l in enumerate(lines) if 'api_code = f"print(apis.' in l]
    assert len(found)==1 and 'self.world.execute(api_code)' in lines[found[0]]
    raw=ROOT+'appworld-leaderboard/'+LB+'/'+P
    ptr=get(raw,300);dg,n=re.search(rb'oid sha256:([0-9a-f]{64})\nsize (\d+)',ptr).groups()
    url=raw.replace('raw.githubusercontent.com/','media.githubusercontent.com/media/')
    assert int(n)<14000000
    b=get(url,int(n));assert len(b)==int(n) and D(b)==dg.decode()
    fields={};ver={}
    with central(b,constants()) as z:
        for item in z.infolist():
            m=re.search(r'/81be677_3/(logs/(?:api_calls\.jsonl|environment_io\.md)|version/(?:code|data)\.txt)$',item.filename)
            if not m:continue
            fields[m[1]]={'path':item.filename,'bytes':item.file_size,'crc32':format(item.CRC,'08x')}
            if m[1].startswith('version/'):assert item.file_size<32;ver[m[1]]=z.read(item).decode().strip()
    assert len(fields)==4 and set(ver.values())=={'0.1.0'} and min(i['bytes'] for i in fields.values())>0
    obj={'source_pointer':raw,'source_url':url,'archive_sha256':D(b),'archive_bytes':len(b),'experiment':'ipfuncall_gpt4turbo_test_challenge',
         'official_config':core+cfg,'config_sha256':D(conf),'inferrer':core+rel,'inferrer_sha256':D(code),'print_execute_lines':[found[0],found[0]+1],
         'versions':ver,'native_members':fields,'log_bodies_opened':0,'candidate_count':1,'third_party_sources_needed':False,
         'coverage':'Same task ID and matching code/data version; wrapper emits each dispatched tool return to stdout. A valid order lookup, a complete order, necessary fields or matching user/date is not independently shown by the directory.'}
    dest=HERE/'alternative.json';v=(json.dumps(obj,indent=2)+'\n').encode()
    if dest.exists():assert dest.read_bytes()==v
    else:dest.write_bytes(v)
    print(ver,[(f,k['bytes']) for f,k in fields.items()])
if __name__=='__main__':run()
