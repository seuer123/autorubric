"""Allowlist only. No raw attempts, transcripts, local environment, or private directories."""
import sys,zipfile,subprocess,json,hashlib,shutil,tempfile
from pathlib import Path
from replay import BASE,REPORTS
SOURCE='''case_evidence.py independent_check.py format_check.py follow.py follow_freeze.py follow_stats.py certificates.py adaptive.py analysis.py audit_results.py available_qa.py ready_t.py batchio.py bundle.py collect.py costs.py coverage_equivalence.py delivery_stats.py sourcecheck.py rule_ids.py propagation.py dp.py enumerate_sets.py extra_stats.py feedback.py feedback_check.py finish_local.sh gate.py hist_release.py history_eval.py inference.py inference_initial.py labels.py materials.py partitions.py pipeline.py progress.py prompts.py quality.py recover.py repeat.py replay.py run_primary.sh selectset.py small.py stages.py test_stats.py tests.py tracecheck.py transport.py verify_dp.py viewer.py viewer.html.in'''
DOCS='''format_scope.md FOLLOWUP.md follow.lock certificate_note.md README.md PLAN.md SCOPE.md ADDITIONAL.md ADAPTIVE.md protocol_extension.md runtime_notes.md audit_scope.md dp.md recovery.md evidence_scope.md selection.lock execution.lock expanded.lock diagnostics.lock synthesis.lock audit.lock dp.lock evidence.lock requirements.txt'''
INPUTS='''case_evidence.csv format_check.csv follow_calls.csv follow_predictions.csv follow_rules.csv follow_provenance.csv follow_predictions.lock.json adaptive_selection.csv batches.json call_log.csv decisions.csv evidence_audit.csv rule_ids.csv feedback.csv history_summary.json predictions.csv predictions.lock.json provenance.csv provenance.json references.csv replicate_batches.json rubric_audit.csv selection2.csv selection3.csv selection4.csv selection5.csv signals.csv usage.csv'''
def run(dest):
 files=sorted(SOURCE.split()+DOCS.split()+INPUTS.split()+REPORTS)
 assert len(files)==len(set(files)) and dest.suffix=='.zip'
 at='AutoRubric-20261220'
 digests=[]
 with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=8) as z:
  for name in files:
   assert name==Path(name).name and not name.startswith('.') and (BASE/name).is_file()
   data=(BASE/name).read_bytes()
   digests.append(hashlib.sha256(data).hexdigest()+'  '+name+'\n')
   z.writestr(at+'/'+name,data)
  z.writestr(at+'/MANIFEST.sha256',''.join(digests))
 with tempfile.TemporaryDirectory() as temp,zipfile.ZipFile(dest) as z:
  assert z.testzip() is None and len(z.namelist())==len(files)+1
  z.extractall(temp)
  subprocess.run([sys.executable,'-B','replay.py'],cwd=Path(temp)/at,check=True)
 print(dest,len(files)+1,dest.stat().st_size,hashlib.sha256(dest.read_bytes()).hexdigest())
if __name__=='__main__':run(Path(sys.argv[1]).resolve())
