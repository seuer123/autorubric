from pathlib import Path
import json
from verify import check
from inventory import HERE,EXP,V8,sha
def main():
    check(False)
    fs=[HERE/n for n in ('README.md','source.parquet','source_card.md','register.json','verified_tasks.json','verified_policy.md','verified_sources.json','release_objects.json','pin_compatibility.py','inventory.py','tracks.json','pools.json','summary.json','crosscheck.json','verify.py','seal.py')]
    fs += [V8/n for n in ('inventory.json','catalog.py','policy_evidence.json','identity_sensitivity.json')]
    fs += [EXP/'scale_v2_dev/source_expansion/project_json.py',EXP/'scale_v1/tool/source_manifest.json',EXP/'formal_v1/exposure.json',EXP/'scale_v6_dev/prospective/queue.lock.json']
    out={'source':'HF 23e3afcdd9492e9e6cc240c124be07665a8d211b, original variant only for visible rows','files':{str(p.relative_to(EXP)):sha(p) for p in sorted(fs)}}
    path=HERE/'delivery.lock.json';text=json.dumps(out,indent=2,sort_keys=True)+'\n'
    if not path.exists():path.write_text(text)
    assert path.read_text()==text
    print('delivery',sha(path))
if __name__=='__main__':main()
