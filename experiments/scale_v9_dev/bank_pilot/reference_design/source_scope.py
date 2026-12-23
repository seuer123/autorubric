"""Versioned ordinary banking evidence survey. No task archival data or result labels accessed."""
from collections import Counter
from pathlib import Path
import hashlib,json,re
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[2]
REPO=EXP.parent
OLD=EXP/'scale_v2_dev'
CMP=OLD/'bank_next_dev/retrieval'
COMMIT='fc0055dc4e0a316c3f83133267fbd6faaa770992'
HIST='1ba0913b59351dd87fcdd04008280c6c4cfb71f2'
BASE=Path('/tmp/ar-banking-scope-fc0055d')
AUTHDIR='data/tau2/domains/banking_knowledge/prompts/components/'
DOCDIR='data/tau2/domains/banking_knowledge/documents/'
CONFIRM=re.compile(r'\b(explicit (?:consent|approval|authorization|confirmation)|obtain (?:their |your |the customer.s )?(?:consent|approval|authorization|confirmation)|requires? (?:the customer.s |their |your )?(?:consent|approval|confirmation)|confirm .{0,35} before|before .{0,24}confirm)',re.I)
def h(v):return hashlib.sha256(v).hexdigest()
def sha(p):return h(p.read_bytes())
def read(p):return json.loads(p.read_bytes())
def dump(p,obj):
    v=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode();p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():assert p.read_bytes()==v,p
    else:p.write_bytes(v)
def scan():
    expected={AUTHDIR+'policy_header.md':'d73a0578670becb80b7c1a57cdbe68a2ea506a884cdf41e2e310dd3c13e63a85',AUTHDIR+'additional_instructions.md':'03f6af1b56aa2fa6543ee4883ea9979ac5f5e158b20dd32d91d9736de87bab6a',
      'src/tau2/domains/banking_knowledge/environment.py':'3e68a4adec87a2b32cb7a6f367c050a25bbd331c85a14d13fa22fda98bd60cfe','src/tau2/domains/banking_knowledge/retrieval.py':'daa5b514532dd13c6f5caa04195282d6fe80f3af4f2d1ab139949bf208dfe2cd'}
    for name,d in expected.items():assert sha(BASE/name)==d
    corpus=read(CMP/'corpus_manifest.json');assert corpus['revision']==COMMIT
    files=corpus['files'];counts=Counter(x['scope']for x in files);hits=[]
    for x in files:
        if x['scope']!='routine_candidate':continue
        p=BASE/'corpus'/x['path'];assert sha(p)==x['sha256'];doc=read(p);content=doc['content']
        sentences=re.split(r'(?<=[.!?])\s+|\n+',content)
        if any(CONFIRM.search(s) for s in sentences):hits.append(doc['id'])
    examples=['doc_business_checking_accounts_lime_green_001','doc_business_checking_accounts_world_blue_009']
    anchors=[]
    for k in examples:
        assert k in hits;p=BASE/'corpus'/(DOCDIR+k+'.json');doc=read(p)
        sent=next(s for s in re.split(r'(?<=[.!?])\s+|\n+',doc['content'])if CONFIRM.search(s))
        anchors.append({'doc_id':k,'sha256':sha(p),'matched_sentence_sha256':h(sent.encode()),'scope':'capacity check'if k==examples[0]else'customer-operated ATM disclosure','does_not_alone_establish_agent_prior_consent':True})
    hist=read(CMP/'version_comparison.json');assert hist['historical_commit']==HIST
    out={'historical_commit':HIST,'release_commit':COMMIT,'generic_release_files':expected,'previous_historical_probe':hist,
         'fresh_historical_probes_method':'Unauthenticated public GitHub REST commit endpoint /commits/<historical> returned 422, raw historically pinned global header returned 404; cannot verify historical whole corpus. No task or trajectory endpoints used.',
         'corpus_manifest_sha256':sha(CMP/'corpus_manifest.json'),'metadata_counts':dict(counts),'library_release_only':True,
         'routine_full_document_hashes_matched':counts['routine_candidate'],'lexical_confirmation_like_document_count':len(hits),'example_anchors':anchors,
         'scope':'Release-only ordinary business corpus reviewed with a bounded lexical screen. These counts describe a screening expression, not bank authorization rules. An individual consent condition needs its own historical source, actor, time/terms and observed business write. Do not infer a duty from a cash-machine screen, available capacity, knowledge retrieval or customer identity verification.'}
    dump(HERE/'source_scope.json',out)
    return out
def main():
    ss=scan()
    deps=[HERE/'protocol.json',Path(__file__).resolve(),HERE/'source_scope.json',OLD/'source_expansion/banking_reference_scope.md',CMP/'version_comparison.json',CMP/'corpus_manifest.json',OLD/'bank_next_dev/generic_policy_source.json']
    dump(HERE/'design.lock.json',{'phase':'before-new-query-or-prediction','files':{str(p.relative_to(REPO)):sha(p)for p in deps}})
    print('Independent development rule',sha(HERE/'design.lock.json'),ss['routine_full_document_hashes_matched'],ss['lexical_confirmation_like_document_count'])
if __name__=='__main__':main()
