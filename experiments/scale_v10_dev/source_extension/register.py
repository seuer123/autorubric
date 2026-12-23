"""Register exactly two cross-provider archive-directory probes, frozen to the already used cohorts."""
import hashlib,json,sys
from pathlib import Path
D=Path(__file__).resolve().parent
EXP=D.parents[1]
HF_REV='e7dcedc82b4f4bc819a170fd6616bdb44841c71e'
HARNESS='16bb03ebc11577fb5ea6dc8bb6c968387085e6aa'
HF='https://huggingface.co'
PREFIX='https://raw.githubusercontent.com/princeton-pli/hal-harness/'+HARNESS+'/'
PICKS={'taubench_airline_taubench_toolcalling_gpt4120250414_1760371184_UPLOAD.zip':'OpenAI / GPT-4.1 (filename label)',
       'taubench_airline_taubench_toolcalling_gemini20flash001_1760387340_UPLOAD.zip':'Google / Gemini 2.0 Flash (filename label)'}
def sha(blob):return hashlib.sha256(blob).hexdigest()
def load(p):return json.loads(p.read_bytes())
def save(name,value,create=False):
    path=D/name
    data=(json.dumps(value,indent=2,ensure_ascii=False)+'\n').encode()
    if create and not path.exists():path.write_bytes(data)
    assert path.read_bytes()==data,name
def plan(create=False):
    base=EXP/'scale_v3_dev/next_cohort'
    old=load(base/'split.lock.json')['selection']
    meta=load(base/'candidate_runs.json')
    formal=EXP/'formal_v1/tool/materials/role_index.json'
    used=load(formal)['tasks']
    scopes={r['source_task']:{'cohort':'formal47','scenario_opaque_sha256':r['source_scenario_opaque_sha256']} for r in used}
    for t in (r['task_id'] for r in old):
        assert t not in scopes
        fp={r['scenario_sha256'] for r in meta if r['task']==t}
        assert len(fp)==1
        scopes[t]={'cohort':'old18','scenario_opaque_sha256':fp.pop()}
    assert len(scopes)==65 and all(t.startswith(('tau-airline-','tau-retail-')) for t in scopes)
    p={'source_commit':HF_REV,'documentation_revision':HARNESS,'eligible_old_task_ids':scopes,'sample_archives':PICKS,
       'selection':'Two named provider groups, each from the toolcalling adapter; public central directory is the maximum archive view when publication specifies encryption or gated access. No third-party decoded mirrors, credentials or member bodies.',
       'admission':'Need no access restriction or encryption; addressability by allowed task without reading others; verified same original scenario facts/version and visible action+same-call reply, public statement and source termination; no prior visible-fingerprint/exposure duplicate. Distinct model names alone are insufficient.',
       'scope':'Original used 47+18 only. No Query or evaluation results, no reserve, no other domain archive, no model calls or trace execution. No large aggregate download. Hard limit 100 MiB, initially directory+metadata only.',
       'source_metadata_hashes':{str(p.relative_to(EXP)):sha(p.read_bytes()) for p in [formal,base/'split.lock.json',base/'candidate_runs.json',Path(__file__).resolve()]}}
    save('design.lock.json',p,create)
    return p
if __name__=='__main__':plan('--create' in sys.argv);print(sha((D/'design.lock.json').read_bytes()))
