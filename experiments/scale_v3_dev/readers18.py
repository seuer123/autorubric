"""Replicate the two independent full-source reading protocols on all 36 new queries."""
import argparse
from pathlib import Path
import sys
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'fresh'))
import readers as fixed
from study_io import load,save,sha
HERE=BASE/'next_cohort'
def main(role):
    merged=HERE/'materials.lock.json'
    assert sha(merged)=='6a54e72e7beeea557c8bc6d4e031b5bdf48677a146298dc4b1b6a796475e014a'
    files=sorted((HERE/'scoring').glob('*.json'))
    assert len(files)==18 and all(len(load(p)['queries'])==2 for p in files)
    save(HERE/'reference'/role/'replication.json',{'adapter_sha256':sha(__file__),'worker_sha256':sha(fixed.reader.__file__),
        'original_reference_preparation_sha256':sha(fixed.__file__),'material_hash':sha(merged),'planned_tasks':18,'planned_reads_per_reader':36,
        'purpose':'Same two blind full-trajectory C/R readings as the six-task development study; no reference, method predictions, Support, reward or hidden intent included. Retain all tasks, readers are the same model lineage.'})
    fixed.HERE=HERE
    fixed.main(role)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('role',choices=['primary','repeat']);main(p.parse_args().role)
