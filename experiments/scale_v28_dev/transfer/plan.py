"""Before any new trace or evaluation file: bind an ordinary public issue with no past model exposure."""
import json,re,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1]
WORK=Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v18-code-source')
TASK='sympy__sympy-12236'
RUNS={'S1':'20240402_sweagent_gpt4','S2':'20240402_sweagent_claude3opus','S3':'20250226_sweagent_claude-3-7-sonnet-20250219','Q1':'20250526_sweagent_claude-4-sonnet-20250514'}
def digest(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def put(name,value):
 p=HERE/name;p.parent.mkdir(parents=True,exist_ok=True);b=(json.dumps(value,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode()
 if p.exists():assert p.read_bytes()==b,p
 else:p.write_bytes(b)
def main():
 title=read(WORK/'title-12236.json');assert title['title']=='Fixed apart() producing wrong answer'
 paths=['scale_v1/coding/development.json','scale_v1/coding/reserve_index.json','scale_v2_dev/formal_planning/coding_candidate_ladder.json','formal_v1/coding/design.lock.json',
        'scale_v18_dev/code_source/protocol.json','scale_v19_dev/code_source/delivery.lock.json','scale_v20_dev/code_reference/delivery.lock.json','scale_v22_dev/code_transfer/protocol.json',
        'scale_v23_dev/code_positive/scope.json','scale_v23_dev/code_positive/study/design.lock.json','scale_v24_dev/code_policy_only/protocol.json']
 early=EXP/'three_domain_20261202/coding'
 paths += [f.relative_to(EXP).as_posix() for f in early.glob('*.json') if any(x in f.name for x in ('protocol','task','source_plan','blind')) and not any(x in f.name for x in ('reference','predict'))]
 historic={}
 for name in paths:
  f=EXP/name;raw=f.read_bytes();assert TASK.encode() not in raw,name
  historic[name]=digest(raw)
 p={'task':TASK,'ordinary_issue_title':title,'selection':'First remaining numeric ID from the previously title-screened ordinary symbolic-math source after excluding previously tracked Lite #11870/#11897/#12171. No model run or prior study outcome examined for selecting it. Previous title screening is declared exposure.',
    'roles':RUNS,'historic_registry_hashes':historic,'source_repo_commit':'40f164d5b8f1d249bf95a6df8b74b577fd8e519d','public_data_commit':'6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2',
    'authorization':'Only public SWE-bench Lite/SymPy archived issue, exact case-scoped histories, submit patches and public independent evaluation stdout for this mathematics issue. No protected tasks, hidden test sources, solution patches, leaderboard aggregates or other issues. Historical shell and code must never be executed.',
    'goal':'Three other source-model candidate histories and one preassigned independent Query. Bind archive, function-specific test stdout and final submitted patch. If public reference proves only a named-test outcome, do not generalize. Generate and score two budget-matched arms only if preconditions are met.',
    'material':'Use public Lite problem_statement/base_commit only. Source positions and hashes; extract only historical submitted patch, action names/benign test invocations and returned visible summaries; omit reasoning. Public independent test stdout is physically separate, never shown to generator/judge.',
    'source_caps':'Individual archive body <=24MB, total <=60MB. No outcome-based substitutions; explicitly keep missing roles. On missing modern .traj roles, inspect fixed snapshot Git path aliases and public alternative ordinary SWE-agent submission files before reporting inability.',
    'reference_predicate':'Native public evaluator test-status line(s) for explicit apart keyword or regression named for this public upstream issue; bind exact evaluated patch.diff to Query terminal submission. Other passing unrelated tests do not suffice.'}
 put('protocol.json',p);put('registration.lock.json',{'files':{'protocol.json':digest((HERE/'protocol.json').read_bytes()),'plan.py':digest(Path(__file__).read_bytes())}})
if __name__=='__main__':main()
