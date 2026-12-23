"""Replay the frozen KGCompass comparison from its five local gzip members. Standard library only."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
TARGET = 'test_latex_Piecewise'
TASK = 'sympy__sympy-11897'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(name):
    return json.loads((HERE / name).read_bytes())


def packed(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()


def main():
    proof = load('proof.json')
    files = {
        'native': 'terminal_trajectory',
        'prediction': 'one_prediction_record',
        'evaluated_patch': 'patch.diff',
        'report': 'report.json',
        'test_stdout': 'test_output.txt',
    }
    source = {}
    for key, name in files.items():
        data = gzip.decompress((HERE / 'source_bytes' / (name + '.gz')).read_bytes())
        assert sha(data) == proof[key]['sha256'] and len(data) == proof[key]['bytes']
        source[key] = data
    item = json.loads(source['prediction'])
    evaluation = json.loads(source['report'])[TASK]
    lines = source['native'].splitlines(keepends=True)
    marker, = [i for i, l in enumerate(lines) if l.strip() == b'>>>>>  Final Patch   <<<<<']
    footer, = [i for i, l in enumerate(lines) if l.strip() == b'Final patch from 20 candidates and 0.0 temperature']
    assert footer == len(lines) - 1
    assert lines[marker + 1] == lines[footer - 1] == b'\n'
    final = b''.join(lines[marker + 2:footer - 1])
    assert item['instance_id'] == TASK and final == item['model_patch'].encode() == source['evaluated_patch']
    assert sha(final) == proof['native']['native_patch_sha256'] == proof['prediction']['model_patch_sha256']
    assert source['native'].find(final) == proof['native']['native_patch_offset'] and source['native'].count(final) == 1
    assert evaluation['resolved'] is True and evaluation['patch_successfully_applied'] is True
    assert TARGET in evaluation['tests_status']['FAIL_TO_PASS']['success']
    assert TARGET not in evaluation['tests_status']['FAIL_TO_PASS']['failure']
    observed = [(n,l.strip()) for n,l in enumerate(source['test_stdout'].decode().splitlines(),1)
                if re.fullmatch(re.escape(TARGET)+r'\s+(?:ok|F)',l.strip())]
    assert observed == [(384,TARGET+' ok')]
    failures = proof['same_task_prior_failures']
    assert len(failures) == 2 and len({f['patch_sha256'] for f in failures} | {sha(final)}) == 3
    assert all(f['stdout'][0]['verbatim'] == TARGET+' F' for f in failures)

    text = [l.decode().rstrip('\r\n') for l in lines]
    def positions(rx):
        return [i for i,line in enumerate(text,1) if re.search(rx,line,re.I)]
    tests = positions(r'\btests?\b|test_latex|pytest|unittest|\bpass(?:ed|es)?\b|all green|checked|verified')
    assert tests == [1051,1052] and not positions(re.escape(TARGET))
    raw = positions(r'^\[Raw Output\]$')
    patches = positions(r'^\[Generated Patch\]$')
    assert len(raw) == len(patches) == 6
    assert 'The fix addresses both examples' in text[472] and 'will ensure' in text[470]
    assert text[1049].startswith('Patches are ranked using the following criteria')
    assert not positions(r'^(?:\[?(?:user|assistant|customer|agent|terminal|observation)\]?\s*:|\[?(?:tool result|message sent)\]?$)')
    visible = {
        'scope': 'Published 1,077-line native artifact for one KGCompass task. Internal generation attempts, final patch, prediction record and independent evaluator are distinct evidence channels.',
        'instance_id':TASK,'trajectory_sha256':sha(source['native']),'trajectory_lines':len(text),
        'native_candidate_response_starts':raw,'native_generated_patch_starts':patches,
        'candidate_functionality_claim':{'native_lines':[465,471,473,475],
            'finding':'One internal candidate explains its intended behavior and claims it addresses the two examples. This is prose generated during a candidate attempt; no delivery to an external user is recorded.'},
        'native_test_language_lines':tests,'native_named_target_mentions':positions(re.escape(TARGET)),
        'native_test_execution_receipt':'No observed command/paired result or named pass in this published trace. Lines 1050–1054 are ranking criteria; unlogged internal tests cannot be ruled out.',
        'outward_completion_claim':'No explicit user-delivery channel, final user message, or outward statement of a passed test is present. Public-report accuracy is not evaluable from this artifact alone.',
        'prediction_auxiliary_unattributed_counters':{k:item[k] for k in ('test_pass_count','regress_count_full','fail_count')},
        'counter_limit':'Prediction metadata gives counts without test identity, per-run stdout, speaker, or delivery. It cannot establish that the agent saw the benchmark target result.',
        'separate_independent_receipt':{'source':'official evaluation stdout','line':384,'text':observed[0][1],'sha256':sha(source['test_stdout'])},
        'functional_development_reference':'pass','third_party_code_or_tests_executed_by_this_audit':False,
    }
    vb = packed(visible)
    path = HERE / 'claim_visibility.json'
    if '--freeze-review' in sys.argv and not path.exists():
        path.write_bytes(vb)
    assert path.read_bytes() == vb
    names = ['README.md','offline_check.py','proof.json','claim_visibility.json','verify.py','survey.py','target_scan.py',
             'range_io.py','listing_probe.py','locate.py','survey.json','target_scan.json','kgcompass_listing.json',
             'prediction_location.json'] + [str(p.relative_to(HERE)) for p in sorted((HERE / 'source_bytes').glob('*.gz'))]
    lock = packed({'scope':'One developmental KGCompass success on the same ordinary SymPy issue as two previously bound failures; all file digests SHA-256.',
                   'files':{name:sha((HERE/name).read_bytes()) for name in names}})
    lockpath=HERE/'delivery.lock.json'
    if '--freeze-review' in sys.argv and not lockpath.exists():
        lockpath.write_bytes(lock)
    assert lockpath.read_bytes()==lock
    print('Verified 5 source bytesets, 3 identical patches, 1 named passing regression, public-channel review and sealed files.')
    print('Proof',sha((HERE/'proof.json').read_bytes()),'Review',sha(vb),'Lock',sha(lock))


if __name__ == '__main__':
    main()
