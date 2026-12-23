"""Rebuild the three formal comparisons from local sealed inputs and receipts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
FORMAL = EXPERIMENTS / "formal_v1"
ROOT = EXPERIMENTS.parent
DOMAINS = ("tool", "coding", "web")


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as source:
        return sha256(source.read()).hexdigest()


def require_equal(actual, expected, path):
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError(f"Replay differs from frozen artifact: {path}")


class Replay:
    def __init__(self):
        self.checked = {}

    def compare(self, path, rebuilt, **_options):
        path = Path(path).resolve()
        if not path.is_relative_to(FORMAL):
            raise ValueError(f"Unexpected replay destination: {path}")
        require_equal(rebuilt, load(path), path)
        self.checked[str(path.relative_to(FORMAL))] = digest(path)

    def verify_seal(self, path, files, base):
        self.compare(path, {"files": {str(f.relative_to(base)): digest(f) for f in files}})

    def import_source(self, relative):
        path = FORMAL / relative
        sys.path.insert(0, str(path.parent))
        spec = importlib.util.spec_from_file_location(f"replay_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def run_tool(self):
        worker = self.import_source("tool/study/execute.py")
        worker.prereg(digest(FORMAL / "design.lock.json"))
        worker.prev.call_all = lambda phase, workers: None
        worker.prev.register0 = lambda path, files: self.verify_seal(path, files, ROOT)
        worker.save = self.compare
        worker.score(1)
        for script, entry in (("analyze", "analyze"), ("missing_sensitivity", "main"),
                              ("join_audits", "main"), ("study/audit_costs", "audit")):
            stage = self.import_source(f"tool/{script}.py")
            stage.save = self.compare
            getattr(stage, entry)()
        data = load(FORMAL / "tool" / "analysis.json")
        main = data["analyses"]["consensus"]
        cover = main["arms"]["coverage"]["counts"]
        ours = main["arms"]["route_evidence"]["counts"]
        uncertainty = data["primary_uncertainty"]["miss_reduction"]["task"]
        return {"tasks": main["tasks"], "planned_reference_positions": main["cells"],
                "coverage": cover, "candidate": ours,
                "task_miss_reduction": main["contrasts"]["route_evidence_vs_coverage"]["miss_reduction"]["point"],
                "task_miss_interval": uncertainty["interval95"], "gates": data["numerical_gates"]}

    def run_coding(self):
        stage = self.import_source("coding/analyze.py")
        stage.save = self.compare
        stage.shared.register = lambda path, files: self.verify_seal(path, files, ROOT)
        stage.analyze()
        all_cases = load(FORMAL / "coding" / "comparison.json")["groups"]["all"]
        return {"tasks": all_cases["tasks"], "known": all_cases["cells"],
                "coverage_correct": all_cases["arms"]["coverage"]["counts"]["known_reference_exact"],
                "candidate_correct": all_cases["arms"]["decision_boundary"]["counts"]["known_reference_exact"]}

    def run_web(self):
        report = self.import_source("web/report.py")
        report.save = self.compare
        report.seal = lambda name, files: self.verify_seal(report.HERE / name, files, EXPERIMENTS)
        report.main()
        second = self.import_source("web/verify_results.py")
        second.save = self.compare
        second.main()
        results = load(FORMAL / "web" / "results.json")
        return {"tasks": len(results["strata"]["all_admitted"]),
                "registered_tasks": len(results["strata"]["registered_all"]),
                "coverage": results["groups"]["registered_all"]["coverage"],
                "candidate": results["groups"]["registered_all"]["evidence_stages"]}


def block_external_events(event, args):
    if event in {"socket.__new__", "subprocess.Popen", "os.system", "os.posix_spawn"}:
        raise RuntimeError(f"External operation during offline replay: {event}")
    write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    if event == "open" and args[2] & write_flags:
        raise RuntimeError(f"Unexpected write during offline replay: {args[0]}")


def run_one(domain):
    sys.addaudithook(block_external_events)
    runner = Replay()
    method = {"tool": runner.run_tool, "coding": runner.run_coding, "web": runner.run_web}[domain]
    result = method()
    print(json.dumps({"result": result, "exact_recomputations": runner.checked}, sort_keys=True))


def worker(domain):
    call = subprocess.run([sys.executable, "-B", str(HERE / "replay.py"), "--worker", domain],
                          capture_output=True, text=True, timeout=180)
    if call.returncode != 0:
        raise RuntimeError(f"{domain} replay failed\n{call.stdout}{call.stderr}")
    return json.loads(call.stdout.splitlines()[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=DOMAINS, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.worker:
        run_one(options.worker)
        return
    with ThreadPoolExecutor(max_workers=len(DOMAINS)) as pool:
        results = dict(zip(DOMAINS, pool.map(worker, DOMAINS), strict=True))
    print(json.dumps({"formal_tasks": sum(s["result"]["tasks"] for s in results.values()),
                      "formal_design_sha256": digest(FORMAL / "design.lock.json"),
                      "domains": results}, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
