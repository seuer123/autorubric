"""Check for remaining openly rendered values of the five verified public birth dates."""
from collections import Counter, defaultdict
from audit_overlay import HERE,V2,read,sources,sha,save,hashfile
from date_alias import SURFACE,TEXT,normalized
from pathlib import Path
import re

def strings(value):
    if isinstance(value,dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value,list):
        for v in value:
            yield from strings(v)
    elif isinstance(value,str):
        yield value

def main():
    idx=read(V2/'source_index.json')['catalog']
    plan=read(V2/'source_plan.json')['catalog']
    data=sources.get(idx['source'],idx['bytes'],plan['catalog_blob'])
    assert len(data)==idx['bytes'] and sha(data)==idx['sha256']
    files=read(HERE/'patches.json')['files']
    cards=[r for r in files if r['file'].startswith('tasks/')]
    private={}
    for row in cards:
        src=row['source'];line=data[src['offset']:src['offset']+src['length']]
        assert sha(line)==src['line_sha256']
        d=sources.Document(line);f=d.fields();task=d.scalar(f['id'])
        assert task==Path(row['file']).stem
        texts=[sources.clean_user(m['content']) for turn in sources.field(d,f,'question') for m in turn if m['role']=='user']
        private[task]={normalized(m['value']) for txt in texts for m in TEXT.finditer(txt) if normalized(m['value']) is not None}
    found=[]
    for row in files:
        obj=read(HERE/row['file']);known=private[obj['task']]
        if not known:continue
        fields=[obj[k] for k in ('initial_config','user_turns') if k in obj]
        fields.extend(e[k] for e in obj.get('events',[]) for k in ('args','result','state','text') if k in e)
        for field in fields:
            for s in strings(field):
                if any(normalized(m.group()) in known for m in SURFACE.finditer(s)):
                    found.append(row['file'])
    result=dict(material_lock_sha256=hashfile(HERE/'material.lock.json'),catalog_sha256=idx['sha256'],additional_source_bytes=len(data),
                all_projected_files=len(files),tasks_with_original_public_birthdate=sum(bool(v) for v in private.values()),
                remaining_known_public_birthdates_in_supported_lexical_forms=len(found),files_with_matches=sorted(set(found)),
                scope='Full English month-name and unambiguous ISO surface forms in visible values. Alternative encodings, unnamed incidental dates and unrelated identifiers are outside this scan. No source date or individual raw-value hash is persisted.')
    save('privacy_audit.json',result)
    print('remaining sources with known date in admitted lexical form:',len(found),'of',len(files),'objects')
if __name__=='__main__':
    main()
