"""Read only this preregistered public instruction from the matching official release."""
from pathlib import Path
import hashlib,json,sys,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from public_fields import D,central,constants,source_bundle
from explorer import field_offsets,space
TASK='81be677_3'
def retrieve():
 r=HERE/'registration.lock.json'
 assert D(r.read_bytes())=='20020041bbe5fff62e9b8b7a1077c11c206d89f215d25c6cfe78366e5939ab59'
 assert D((HERE.parent/'delivery.lock.json').read_bytes())==json.loads(r.read_bytes())['prior_metadata_audit_sha256']
 url,blob=source_bundle()
 with central(blob,constants()) as z:
    matches=[i for i in z.infolist() if i.filename.endswith('/tasks/'+TASK+'/specs.json')]
    if len(matches)!=1:return None,{'task':TASK,'matches':len(matches)}
    member,=matches;assert member.file_size<16384;b=z.read(member);fs,end=field_offsets(b,space(b,0))
    if 'instruction' not in fs:return None,{'task':TASK,'matches':1,'missing_field':'instruction'}
    a,c=fs['instruction'];s=json.loads(b[a:c]);assert isinstance(s,str) and len(s)<4096
    return s,dict(task=TASK,source=url,release_sha256=D(blob),member_path=member.filename,member_sha256=D(b),permitted_field='instruction',
                  instruction_utf8_sha256=D(s.encode()),native_serialized_field_sha256=D(b[a:c]),field_byte_range=[a,c],
                  official_field_loader_url='https://github.com/StonyBrookNLP/appworld/blob/0a749f16da0c516811fe58e59ec9e2217560f54d/src/appworld/task.py#L104',
                  official_loader_sha256='fa4cb04979cac14bd7e85175876943856f496ce6751ea1003ad270561e09c45f')
def main():
 s,meta=retrieve();dst=HERE/'source_witness.json';raw=(json.dumps(meta,indent=2)+'\n').encode()
 if dst.exists():assert dst.read_bytes()==raw
 else:dst.write_bytes(raw)
 if '--inspect' in sys.argv:
    if s is None:print('No verified public instruction')
    elif re.search(r'\b(?:exploit|weapon|gun|shoot|violent|assault|credit.card.number|password|delete.my.account|phish)\b',s,re.I):print('Sensitive or excluded terms found; no display.')
    else:print(s)
 else:print(TASK,meta.get('instruction_utf8_sha256'),'field binding verified')
if __name__=='__main__':main()
