"""Test the revised schema on source pointers from the halted format trial."""
from collections import Counter
from pathlib import Path
import json
import re
import sys

from schema import compile_rules

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'conditional'
sys.path.insert(0,str(HERE.parents[1]/'scale_v1'))
from study_io import save,sha


def main():
    attempted=Counter()
    paths={}
    for f in sorted((OLD/'attempts/gen').glob('*/*.json')):
        d=json.loads(f.read_bytes())
        if d.get('error')!='Invalid observed source ID':
            continue
        inp=OLD/'gen_inputs'/(f.parent.name+'.json')
        packet=json.loads(inp.read_bytes())
        raw=re.sub(r'^(?:~~~|`{3})(?:json)?s*|s*(?:~~~|`{3})$', '', d['raw_answer'].strip())
        value=json.loads(raw)
        attempted['structured_at_old_reference_error']+=1
        ambiguous=False
        for r in value['criteria']:
            refs={}
            for a in r['examples']:
                if type(a) is not list or len(a)<2:
                    ambiguous=True
                else:
                    name,*ids=a
                    refs.setdefault(name,[]).extend(ids)
            r['examples']=refs
        if ambiguous:
            attempted['unmappable_old_shape']+=1
            continue
        try:
            compile_rules(packet,value)
        except ValueError as err:
            attempted['rejected_after_mapping: '+str(err)]+=1
        else:
            attempted['valid_under_v2_pointer_mapping']+=1
        paths[str(f.relative_to(OLD))]=sha(f)
        paths[str(inp.relative_to(OLD))]=sha(inp)
    assert attempted['structured_at_old_reference_error']==12
    save(HERE/'format_regression.json',dict(counts=dict(attempted),old_files=paths,
         policy='Old responses are not used to fill new slots. This changes only the shape of provenance references in a retrospective synthetic mapping test.'))
    print(dict(attempted))


if __name__=='__main__':main()
