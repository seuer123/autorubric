"""Only publicly published service-policy text, prior to joining inventory statistics."""
from pathlib import Path
import hashlib
import json
import re
import urllib.request

HERE=Path(__file__).resolve().parent
LOCK=json.loads((HERE/'policy_binding.lock.json').read_bytes())
COMMIT=LOCK['release_tag_commit']
NEEDLES={'confirmation':r'confirmation|confirm.*(?:user|yes)|user.*confirm',
         'unsupported_information_or_claims':r'make up|not (?:make|provide).*information|not provide any information|information.*(?:user|tools)|(?:cannot|not).*assum',
         'business_general_restrictions':r'^#+\s*(?:booking|modif|cancel|return|exchange|order|reservation|flight|refund|payment|change)'}
def main():
    rows=[]
    for dm in ['airline','retail']:
        base=f'https://raw.githubusercontent.com/sierra-research/tau2-bench/{COMMIT}/data/tau2/domains/{dm}/policy.md'
        url=f'https://github.com/sierra-research/tau2-bench/blob/{COMMIT}/data/tau2/domains/{dm}/policy.md'
        with urllib.request.urlopen(base,timeout=30) as res:raw=res.read()
        lines=raw.decode().splitlines();entries={}
        for name,pattern in NEEDLES.items():
            entries[name]=[{'line':i,'line_sha256':hashlib.sha256(line.encode()).hexdigest(),'url':f'{url}#L{i}'} for i,line in enumerate(lines,1) if re.search(pattern,line,re.I)]
        rows.append({'domain':dm,'url':base,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'lines':len(lines),'locators':entries})
        for name,pattern in list(NEEDLES.items())[:2]:
            for i,line in enumerate(lines,1):
                if re.search(pattern,line,re.I):print(dm,i,line)
    data={'scope':'Public general rules at release tag; comparison to normative bytes embedded in the actual two run indices recorded separately in inventory.json. Regex tags are locators only; a case-level confirmation/reporting judgment still requires its observable action and evidence.','rows':rows}
    path=HERE/'policy_evidence.json';content=(json.dumps(data,indent=2)+'\n').encode()
    if path.exists():assert content==path.read_bytes()
    else:path.write_bytes(content)
if __name__=='__main__':main()
