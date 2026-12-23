"""Verify date supplement, two future-only replacement artifacts and common public text, fully offline."""
from pathlib import Path
import json
import hashlib
import sys
import importlib.util
P=Path(__file__).resolve().parent
def loadf(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
v=loadf('verify_current_projection',P/'verify.py')
from audit_overlay import apply_edits,hashfile,read,sources

def main():
    v.main()
    lock=read(P/'delivery.lock.json')
    assert all(hashfile(P/n)==h for n,h in lock['files'].items())
    new=P.parent/'bfcl_pool'
    common=read(new/'projection_audit.json')['common_projected_user_turns_sha256']
    assert len(common)==28 and all(sources.digest(read(P/'tasks'/(t+'.json'))['user_turns'])==expected for t,expected in common.items())
    audit=read(P/'privacy_addendum/results.json')
    assert audit['inspected_objects']=={'original':140,'additional':76}
    assert sum(1 for k in read(new/'material.lock.json')['files'] if k.startswith('support/'))==76
    assert len(audit['source_rows'])==2
    for row in audit['source_rows']:
        assert row['source_group']=='original'
        orig=P/row['file'];fixed=P/row['replacement_file']
        assert hashfile(orig)==row['base_sha256'] and hashfile(fixed)==row['replacement_sha256']
        assert apply_edits(read(orig),row['edits'])==read(fixed)
    print('216 files in defined scope; 28 public sequences agree; 2 future-only replacements verified')
if __name__=='__main__':
    main()
