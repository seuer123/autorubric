"""Recompute all four evaluations offline; report changes to saved evidence outputs."""
import hashlib
from pathlib import Path
import subprocess
import sys

BASE = Path(__file__).resolve().parent
STEPS = [
    ("check_legacy_evidence.py", ["legacy_evidence.json"]),
    ("tool/summarize.py", ["tool/results.json"]),
    ("coding/summarize.py", ["coding/results.json"]),
    ("web/verify.py", ["web/comparison.json"]),
    ("coverage/make_packets.py", ["coverage/queries.json","coverage/freeze.json","coverage/checked_generation.json"]),
    ("coverage/state_oracle.py", ["coverage/state_reference.json"]),
    ("coverage/summarize.py", ["coverage/results.json"]),
]

def digest(relative):
    return hashlib.sha256((BASE/relative).read_bytes()).hexdigest()

if __name__ == "__main__":
    for script, outputs in STEPS:
        before = {f:digest(f) for f in outputs}
        subprocess.run([sys.executable,"-B",str(BASE/script)], cwd=(BASE/script).parent,check=True,
                       stdout=subprocess.DEVNULL)
        changed = [f for f in outputs if digest(f) != before[f]]
        if changed:
            raise RuntimeError(f"Recomputation changed archived outputs: {changed}")
        print(f"{script}: OK")
