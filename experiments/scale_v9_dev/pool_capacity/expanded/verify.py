"""Replay the published Support-only expansion and every positive business predicate locally."""
import argparse
import contextlib
import io
from itertools import combinations
import sys
from register import CAP, COHORT, EXP, HOME_DIR, REPO, digest, read, register, write_or_verify
import inventory
import project
import compare
from audit import validate_witness
from selector import CLAUSES, features, pair_score


def verify(cache, create):
    with contextlib.redirect_stdout(io.StringIO()):
        inventory.run(cache, False)
        project.project(cache, False)
        compare.main(False)
    rows=read(HOME_DIR/'comparisons.json')['tasks']
    checks={}
    for name,where in [('base',COHORT),('expanded',HOME_DIR)]:
        total=anchors=0
        for row in rows:
            material=read(where/f"generation/{row['task_id']}.json")
            policy={p['text']:p for p in material['policy']}
            clauses={k:{'id':policy[v['text']]['id'],'text':v['text']} for k,v in CLAUSES.items() if v['text'] in policy}
            atoms={s['trajectory_id']:features(s,clauses,{'C','R'}) for s in material['support_pool']}
            for item in row[name]['pairs']:
                pair=item['pair']
                score,ws=pair_score(atoms[pair[0]],atoms[pair[1]])
                assert item['rank']==score
                for w in ws:
                    # Independently check same-object snapshots, timestamps and the semantic
                    # branch of each actual policy axis. Original validator fails closed on
                    # an unknown workflow rather than crediting unverified text matches.
                    anchors+=validate_witness(material,w)
                total+=int(bool(ws))
        checks[name]={'positive_pairs_independently_replayed':total,'checked_source_facts':anchors}
    write_or_verify(HOME_DIR/'independent_checks.json',checks,create)
    paths=[HOME_DIR/n for n in ('README.md','summary.json','comparisons.json','independent_checks.json','design.lock.json',
                                'materials.lock.json','project.py','register.py','compare.py','verify.py')]
    paths.extend([CAP/'delivery.lock.json',EXP/'scale_v9_dev/policy_selector/audit.py'])
    receipt={'stage':'Final independent offline Support-only replay; no scoring','files':{str(p.relative_to(REPO)):digest(p.read_bytes()) for p in paths}}
    write_or_verify(HOME_DIR/'delivery.lock.json',receipt,create)
    print('Verified',checks,'delivery SHA256',digest((HOME_DIR/'delivery.lock.json').read_bytes()))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--cache', type=inventory.Path, default=inventory.CACHE)
    p.add_argument('--create',action='store_true')
    a=p.parse_args()
    verify(a.cache,a.create)
