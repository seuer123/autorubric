"""Register historical source coordinates before reading any newly admitted Support."""
import hashlib
import json
from pathlib import Path
import sys
HOME_DIR = Path(__file__).resolve().parent
CAP = HOME_DIR.parent
EXP = CAP.parents[1]
REPO = EXP.parent
COHORT = EXP / 'scale_v3_dev/next_cohort'
sys.path.insert(0,str(CAP))
from inventory import digest, read, write_or_verify


def register(create):
    inv = read(CAP/'inventory.json')
    seen = []
    for row in inv['tasks']:
        selected = sorted((r for r in row['last_two_records'] if r['eligible']),
                          key=lambda r:(r['file'],r['index']))
        seen.append({'task_id':row['task_id'], 'admitted':selected,
                     'frozen_query_identities':[{k:r[k] for k in ('trajectory_id','source_file','source_index','trial','visible_fingerprint','source_object_bytes_sha256','published_safe_projection_sha256')} for r in row['fixed_query']]})
    assert sum(len(r['admitted']) for r in seen)==35 and all(r['model']=='sonnet-35-new' for s in seen for r in s['admitted'])
    sources = [Path(__file__).resolve(),CAP/'inventory.json',CAP/'delivery.lock.json',COHORT/'materials.lock.json',COHORT/'source_rows.json',
               COHORT/'prepare.py',COHORT/'freeze.py',EXP/'scale_v1/tool/build_sample.py',REPO/'scripts/import_tau.py',EXP/'scale_v1/select_pairs.py',REPO/'lab/coding_method.py',
               EXP/'scale_v9_dev/policy_selector/mechanism.lock.json',EXP/'scale_v9_dev/policy_selector/selector.py',EXP/'scale_v9_dev/policy_selector/clauses.json',
               EXP/'scale_v9_dev/conditional_v2/selection.json'] + [COHORT/f"generation/{s['task_id']}.json" for s in seen]
    design = {'stage':'after capacity metadata; before decoding any added Support or obtaining expanded selector results',
              'source_commit':inv['source_commit'],'scope':'All eighteen existing development task IDs, both independent original held Query records fixed. No other task and no Query body, prediction, reference, outcome field, external service or model.',
              'admission':'Add every listed historical run to its original eight Support examples in fixed file/index order. Original eight examples, objective, policy and endpoint wording are held byte-equivalent. Do not replace an existing Support, vary model mixture deliberately, or resample. All 35 additions are Sonnet. Preserve the original per-record normalization and report its limitations.',
              'selectors':'Use original select_pairs.choose(task,pool)[coverage], then locked selector.select_pair(material,coverage). Exactly two examples for each policy. Verify both 8S pairs against historical conditional_v2/selection.json. No generation or evaluation.',
              'diagnostics':'For both pools enumerate every unordered pair. Compare detectable same-clause contrasting endpoint/clause/workflow/condition types, positive pairs and denominators, best rank, coverage pair and coverage rank, selected pair, strict replacements, newly selected IDs and selected source-model composition. Retain witness coordinates and branch values, check paths/role/adjacent receipts against safe Support before counting. Rank = number of different contrasts, contrasts with two business write attempts, contrasts with two logged outward mentions. Same branch observed twice and extra copies of an existing contrast count separately from new task-level contrast types. Reports are mechanism opportunity only.',
              'deduplication':'Whole archive and original record SHA-256, prior role/same trial disallowlist, historically normalized fingerprints, and safe events canonical digest with the frozen query aliases substituted at the hash boundary. Safe duplicate implies stop, not silent exclusion. No Query payload needed.',
              'limitations':'All additions have the same historical source model. Initial task instances and held evaluation records remain identical. No estimator of error or independent task count. Historical projection masks think tool and omits co-emitted text on those events. Candidate size is larger while selected length remains two.',
              'sources':{str(p.relative_to(REPO)):digest(p.read_bytes()) for p in sources},
              'tasks':seen}
    write_or_verify(HOME_DIR/'design.lock.json',design,create)
    return design

if __name__=='__main__':
    register('--create' in sys.argv)
    print(digest((HOME_DIR/'design.lock.json').read_bytes()))
