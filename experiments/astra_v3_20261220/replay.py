"""Reproduce all numeric reports in a temporary directory. No requests or user credentials."""
from pathlib import Path
import hashlib,tempfile,shutil,subprocess,sys,json
BASE=Path(__file__).resolve().parent
REPORTS=('follow_costs.csv follow_changes.csv follow_scores.csv follow_pairs.csv certificates.csv propagation.csv delivery_effects.csv feedback_counts.csv partition_summary.csv tie_details.csv tie_summary.csv solver_checks.csv history_pairs.csv scores.csv comparisons.csv rubric_scores.csv changed.csv repeat_by_task.csv repeat_counts.csv conditional_comparisons.csv gate_counts.csv gate_effects.csv error_directions.csv different_selection.csv quality_paired.csv costs.csv').split()
def main():
 if not __debug__:raise SystemExit('Run Python without the -O flag.')
 if (BASE/'MANIFEST.sha256').exists():
  for line in (BASE/'MANIFEST.sha256').read_text().splitlines():
   sha,n=line.split('  ',1);assert Path(n).name==n
   assert hashlib.sha256((BASE/n).read_bytes()).hexdigest()==sha,n
  print('Bundle checksums verified',flush=True)
 with tempfile.TemporaryDirectory() as folder:
  root=Path(folder)
  for f in BASE.iterdir():
   if f.is_file() and f.name not in REPORTS and f.suffix in ('.py','.csv','.md','.json','.lock','.sh'):
    shutil.copyfile(f,root/f.name)
  for cmd in ['enumerate_sets.py','coverage_equivalence.py','verify_dp.py --test','verify_dp.py','certificates.py --test','certificates.py','extra_stats.py history','feedback_check.py','partitions.py','test_stats.py','analysis.py','extra_stats.py final','delivery_stats.py','propagation.py','costs.py','audit_results.py','follow_stats.py','independent_check.py']:
   subprocess.run([sys.executable,'-B']+cmd.split(),cwd=root,check=True)
  bad=[]
  for f in REPORTS:
   if (root/f).read_bytes()!=(BASE/f).read_bytes():bad.append(f)
  if bad:raise ValueError('Inspect differences in '+', '.join(bad)+' using the recorded Python and NumPy versions.')
  print(len(REPORTS),'generated reports reproduced byte-for-byte in a temporary directory.')
if __name__=='__main__':main()
