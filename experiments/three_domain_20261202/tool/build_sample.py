"""Rebuild outcome-blind sample from the four pinned public JSON files. Pass source directory via argv."""
import hashlib
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from import_tau import completion_status, normalize_steps, canonical

def dump(relative, obj):
    p = BASE / relative
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")

def main(cache):
    freeze = json.loads((BASE / "protocol.json").read_text())
    old = set(freeze["excluded_old_task_ids"])
    audit = json.loads((ROOT / "data/audit/public_tau_audit.json").read_text())
    files = {Path(s["path"]).name:s for s in audit["source_files"] if s["path"].startswith("historical_trajectories/")}
    selection, supports, queries = [], [], []
    for domain in ["airline", "retail"]:
        models = ["gpt-4o", "sonnet-35-new"]
        sources = {}
        for model in models:
            fn = f"{model}-{domain}.json"
            raw = (cache/fn).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == files[fn]["sha256"], fn
            sources[model] = json.loads(raw)
        for number in sorted(set(r["task_id"] for r in sources[models[0]])):
            task = f"tau-{domain}-{number}"
            if task in old: continue
            seen = set()
            selected = {}
            for model in models:
                candidates = sorted(((i,r) for i,r in enumerate(sources[model]) if r["task_id"] == number),key=lambda ir:ir[1]["trial"])
                runs = []
                for index,r in candidates:
                    complete,why = completion_status(r)
                    if not complete or not any(e.get("content") and e["role"]=="assistant" for e in r["traj"]): continue
                    steps,_ = normalize_steps(r["traj"])
                    signature=hashlib.sha256(canonical(steps)).hexdigest()
                    if signature in seen: continue
                    seen.add(signature)
                    runs.append((index,r["trial"],steps,signature,why))
                    if len(runs)==2: break
                selected[model]=runs
            if any(len(v)!=2 for v in selected.values()):
                selection.append({"skipped":task,"reason":"fewer than two eligible trials per model"})
                continue
            for modelnum,model in enumerate(models,1):
                for position,(index,trial,steps,sig,why) in enumerate(selected[model]):
                    role="query" if position else "support"
                    tid=f"{task}-{role[:1].upper()}{modelnum}"
                    rec={"run":tid,"task":task,"role":role,"steps":steps}
                    (queries if position else supports).append(rec)
                    meta=files[f"{model}-{domain}.json"]
                    selection.append({"run":tid,"model":model,"trial":trial,"record_index":index,"termination":why,"sha256_full_visible":sig,"official_url":meta["url"],"sha256_official_file":meta["sha256"]})
            break
    assert len(supports)==len(queries)==4
    dump("selection_manifest.json",selection)
    dump("generation/support.json",supports)
    dump("blind/queries.json",queries)
    print([row["run"] for row in supports+queries])
if __name__ == "__main__":
    main(Path(sys.argv[1]))
