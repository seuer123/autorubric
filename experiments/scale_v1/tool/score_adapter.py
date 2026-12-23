"""Run the frozen tool scoring pipeline with its missing, already-frozen task objective restored."""
import argparse
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
import run_study as study
from study_io import ARMS,key,load,materials as frozen_materials,save,sha,validate_lock

DOMAIN="tool"
TOOL=BASE/DOMAIN
RUNS=BASE/"runs"/DOMAIN


def verified_objectives():
    validate_lock(RUNS/"generation.lock.json")
    idx=load(RUNS/"gen_index.json")
    tasks=load(TOOL/"development.json")
    if len(tasks)!=10 or set(tasks)!=set(idx):
        raise ValueError("Incomplete tool task index")
    facts={}
    sources={}
    for task in tasks:
        gen=load(TOOL/f"generation/{task}.json")
        base=load(TOOL/f"scoring/{task}.json")
        if "objective" in base or gen["policy"]!=base["policy"] or gen["endpoints"]!=base["endpoints"]:
            raise ValueError("Unexpected original packet schema/content "+task)
        if set(idx[task])!=set(ARMS):
            raise ValueError("Missing generation arm "+task)
        objective=gen["objective"]
        for digest in idx[task].values():
            item=load(RUNS/f"gen_inputs/{digest}.json")
            if key(item)!=digest or item["input"]["objective"]!=objective:
                raise ValueError("Objective mismatch "+task)
        facts[task]=objective
        sources[task]=dict(objective_sha256=key(objective),generation_inputs_by_arm=idx[task],
                           generation_source_sha256=sha(TOOL/f"generation/{task}.json"),
                           scoring_source_sha256=sha(TOOL/f"scoring/{task}.json"))
    return facts,sources


def run(workers):
    facts,sources=verified_objectives()
    manifest=RUNS/"scoring_adapter_manifest.json"
    save(manifest,dict(change="Populate absent objective key of every tool scoring packet from the identical objective in all four frozen generation-arm inputs. The underlying query, policy, endpoints, prompt, model, worker, retry policy and locks are untouched.",adapter_sha256=sha(__file__),
         generation_lock_sha256=sha(RUNS/"generation.lock.json"),scoring_driver_sha256=sha(BASE/"run_study.py"),
         input_packets_manifest_sha256=sha(TOOL/"packets.sha256"),tasks=sources))
    def materialize(domain,task,*,query=False):
        result=frozen_materials(domain,task,query=query)
        if domain==DOMAIN and query:
            result={**result,"objective":facts[task]}
        return result
    # Narrow input adapter for eval_inputs; run_jobs and freeze_scores are the original functions.
    original=study.materials
    try:
        study.materials=materialize
        study.eval_inputs(DOMAIN)
    finally:
        study.materials=original
    study.run_jobs(DOMAIN,"score",workers)
    study.freeze_scores(DOMAIN)
    validate_lock(RUNS/"predictions.lock.json")
    save(RUNS/"prediction_provenance.json",dict(scoring_adapter_manifest_sha256=sha(manifest),
        adapter_sha256=sha(__file__),generation_lock_sha256=sha(RUNS/"generation.lock.json"),
        prediction_lock_sha256=sha(RUNS/"predictions.lock.json"),prediction_payload_sha256=sha(RUNS/"predictions.json")))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=3)
    run(parser.parse_args().workers)
