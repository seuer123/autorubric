"""Verify the archived experiment without running a model. Python 3.11+ recommended."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

BASE = Path(__file__).resolve().parents[1]
EXP = BASE / "experiments"
V3 = EXP / "astra_v3_20261220"
THESIS = BASE / "materials/thesis"

def require(ok, message):
    if not ok:
        raise ValueError(message)

def read(filename):
    with filename.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))

def records(filename):
    rows = read(V3 / filename)
    lookup = {r["key"]: r for r in rows}
    require(len(rows) == len(lookup) == 321, filename)
    return lookup

def verify_core():
    r = records("references.csv")
    a = records("predictions.csv")
    b = records("follow_predictions.csv")
    d = records("selection5.csv")
    m = records("adaptive_selection.csv")
    require(all(r.keys() == f.keys() for f in (a,b,d,m)), "Different case IDs")
    domains = ("tau","web","coding")
    src = EXP / "local_14770_20261213/source/results"
    cases = read(src / "comparison/cases.csv")
    pairs = read(src / "comparison/matched.csv")
    jobs = read(src / "detail/local_jobs.csv")
    counts = Counter((x["task_id"],x["role"]) for x in jobs)
    require(len(jobs) == len(set(j["id"] for j in jobs)) == 14770, "Job count or job IDs")
    require(len(cases) == len(set(c["task_id"] for c in cases)) == 1477, "Case count")
    require(all(counts[c["task_id"],"support"] == 9 and counts[c["task_id"],"query"] == 1
                for c in cases), "Unexpected support/query partition")
    paired = {x["task_id"] for x in pairs}
    require(len(paired) == len(pairs) == 1094, "Paired instances")
    require(paired == {c["task_id"] for c in cases if c["paired_export"]=="1"}, "Mismatched pairs")
    require({i["task"] for i in r.values()} <= paired, "Study references an unpaired instance")
    for domain, expected in zip(domains, [(165,164,105,45),(812,766,136,61),(500,164,80,30)]):
        info = [x for x in r.values() if x["domain"]==domain]
        tally = (sum(c["domain"]==domain for c in cases),
                 sum(c["domain"]==domain for c in pairs),len(info),sum(int(x["target"]) for x in info))
        require(tally==expected, f"Domain mismatch: {domain} {tally}")
        print(f"[OK] {domain:<7} original, paired, evaluated, succeeded = {tally}")
    require({x["model"] for f in ["call_log.csv","follow_calls.csv"] for x in read(V3/f)}
            == {"gpt-6.3-astra"}, "Judge model mismatch")
    for k in r:
        ss, mm, dd, small = [set(x[tag+"_set"][1:]) for x,tag in
                             ((d[k],"S"),(d[k],"M"),(d[k],"D"),(m[k],"D"))]
        require(len(ss)==len(mm)==len(dd)==5 and len(ss & mm)==1
                and ss|mm==set("123456789") and dd<=ss|mm and small<=ss|mm
                and len(small)==int(m[k]["n"]), f"Selection mismatch: {k}")
    require(sum(int(x["S_hist"]) for x in d.values())==106 and
            sum(int(x["M_hist"]) for x in d.values())==170, "Mixed-outcome coverage")
    lengths = (sum(int(x["D_length"]) for x in d.values()),
               sum(int(x["D_length"]) for x in m.values()))
    require(lengths==(1776040,1051035), "Combined length of summaries")
    n = sum(int(x["n"]) for x in m.values())
    require(n==856, "Adaptive count")
    print(f"[OK] historical samples 1605 -> {n}. Selected summary characters {lengths[0]} -> {lengths[1]}.")
    predicted = {k:{**a[k],**b[k]} for k in r}
    def correct(method):
        return {k for k in r if predicted[k][method] == r[k]["target"]}
    targets = {"J":228,"Dg":231,"Dx":241,"Jrep":231,"Grep":231,"FX":241,"FT":241,"FM":226}
    for method,total in targets.items():
        require(len(correct(method))==total, method)
        print(f"[OK] {method:5} {total}/321  {100*total/321:.2f}%")
    for u,v,x,y in (("Dg","J",16,13),("Dx","J",22,9),("FX","Jrep",18,8),("FT","FM",19,4)):
        require((len(correct(u)-correct(v)),len(correct(v)-correct(u)))==(x,y),f"Changes: {u}/{v}")
    for name in ("selection","execution","expanded","diagnostics","synthesis","audit","evidence","dp","follow"):
        for row in (V3 / f"{name}.lock").read_text().splitlines():
            sha, f = row.split()
            if name=="selection" and f=="inference.py":
                f = "inference_initial.py"
            require(Path(f).name == f and hashlib.sha256((V3/f).read_bytes()).hexdigest()==sha, f"{name}: {f}")
    print("[OK] experiment locks verified")

def run(cwd, *args):
    subprocess.run([sys.executable,"-B",*args],cwd=cwd,check=True)

def verify_history():
    """Read every supplementary item in memory without executing or extracting it."""
    base = BASE / "materials/history"
    bundle = base / "research-history.zip"
    index = base / "index.tsv"
    require(hashlib.sha256(bundle.read_bytes()).hexdigest() ==
            "9a0c21f180c33531244f8c38a0b6495f845ced04dda11f35910dd99303ca786d", "History archive differs")
    require(hashlib.sha256(index.read_bytes()).hexdigest() ==
            "d56ae7d4481c486b906369607dd3831a3af306aa4d2082b7e30b74696357fada", "History index differs")
    with index.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    names = [row["file"] for row in rows]
    require(len(names) == len(set(names)) == 174, "History count differs")
    with zipfile.ZipFile(bundle) as files:
        require(files.namelist() == names, "History entries differ")
        for row in rows:
            name = row["file"]
            data = files.read(name)
            require(len(data) == int(row["bytes"]) and hashlib.sha256(data).hexdigest() == row["sha256"],
                    f"History material differs: {name}")
    print("[OK] verified 174 historical experiment and writing files")

def verify_evidence():
    """Scripts that regenerate intermediate tables run only in a scratch copy."""
    require((V3/"private/keys.csv").is_file(), "Run handoff/restore.py --core first")
    with tempfile.TemporaryDirectory(prefix="autorubric-proof-") as temp:
        exp = Path(temp)
        for k in ["trajectories_v1_20261214","paired_v2_20261214","reference_contrast_20261214","local_14770_20261213"]:
            try:
                (exp / k).symlink_to(EXP/k, target_is_directory=True)
            except OSError:
                shutil.copytree(EXP/k,exp/k,ignore=shutil.ignore_patterns(".git","env","model","dj","dj39","build","__pycache__"))
        work = exp/V3.name
        shutil.copytree(V3,work,ignore=shutil.ignore_patterns("__pycache__",".venv"))
        for args in [("tracecheck.py",),("sourcecheck.py",),("follow.py","check"),("follow_freeze.py",)]:
            run(work,*args)
        for item in ("usage.csv","call_log.csv","provenance.csv","provenance.json","evidence_audit.csv",
                     "follow_predictions.csv","follow_calls.csv","follow_rules.csv","follow_provenance.csv"):
            require((work/item).read_bytes()==(V3/item).read_bytes(),f"Evidence mismatch: {item}")
    print("[OK] verified original batches, held-out observations, responses and feedback assignments")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--paper",action="store_true",help="Check manuscript references, data tables and reported results")
    p.add_argument("--evidence",action="store_true",help="Verify inputs and model responses after restoring the core archive")
    p.add_argument("--reports",action="store_true",help="Recompute 26 reports, requires the experiment's pinned NumPy")
    opts=p.parse_args()
    verify_core()
    if opts.paper:
        verify_history()
        for f in ("check_paper.py","check_claims.py","verify_follow.py"):
            run(THESIS,"build-source/"+f)
    if opts.evidence:
        verify_evidence()
    if opts.reports:
        run(V3,"replay.py")
    print("[OK] finished offline. No inference requests.")

if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Use Python without -O.")
    main()

