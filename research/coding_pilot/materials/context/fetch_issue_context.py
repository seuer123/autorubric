#!/usr/bin/env python3
"""Fetch issue-selected initial files at immutable task base commits.

Reads only task metadata. Does not fetch PR heads, patches, tests, or trajectories.
File selections must be justified from problem_statement, not solution artifacts.
"""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

LIMIT = 24000
SELECTIONS = {
    "django__django-11099": ["django/contrib/auth/validators.py"],
    "django__django-10999": ["django/utils/dateparse.py"],
    "pytest-dev__pytest-5809": ["src/_pytest/pastebin.py"],
    "django__django-15731": ["django/db/models/manager.py"],
    "sympy__sympy-24539": [{"path": "sympy/polys/rings.py", "ranges": [(1, 34), (556, 628)], "basis": "Issue explicitly links rings.py and PolyElement.as_expr(); include imports plus PolyElement declaration and methods through as_expr_dict()."}],
    "django__django-16569": ["django/forms/formsets.py"],
    "django__django-13410": ["django/core/files/locks.py"],
    "sympy__sympy-16886": [{"path": "sympy/crypto/crypto.py", "ranges": [(1507, 1619)], "basis": "Issue names crypto.crypto and the Morse map (with simpy typo); verify morse_char/encode_morse/decode_morse in baseline path; include complete Morse section only."}],
    "django__django-14089": [{"path": "django/utils/datastructures.py", "basis": "Issue names OrderedSet; hypothesize standard Django utility path and verify class OrderedSet in this baseline file."}],
    "django__django-9296": [{"path": "django/core/paginator.py", "basis": "Issue names Paginator; hypothesize standard Django paginator module and verify class Paginator in this baseline file."}],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", action="append", help="Task IDs; default is all visible dev tasks")
    args = parser.parse_args()
    outdir = Path(__file__).resolve().parent
    task_root = outdir.parent / "tasks"
    pilot = outdir.parents[1]
    visible = json.loads((pilot / "visible_tasks_v2.json").read_text(encoding="utf-8"))
    tasks = {t["instance_id"]: t for t in visible["tasks"]}
    selected = args.task or list(tasks)
    for task_id in selected:
        if task_id in tasks:
            task = tasks[task_id]
        else:
            task = json.loads((task_root / (task_id + ".json")).read_text(encoding="utf-8"))
        repo, commit = task["repo"], task["base_commit"]
        sources, notes, byte_count = [], [], 0
        for selection in SELECTIONS.get(task_id, []):
            config = {"path": selection} if isinstance(selection, str) else selection
            path = config["path"]
            url = f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"
            request = urllib.request.Request(url, headers={"User-Agent": "issue-base-context-retrieval/1.0"})
            with urllib.request.urlopen(request, timeout=45) as response:
                raw = response.read()
            text = raw.decode("utf-8")
            lines = text.splitlines(keepends=True)
            ranges = config.get("ranges", [(1, len(lines))])
            if "basis" in config:
                notes.append(config["basis"])
            if "ranges" in config:
                notes.append(f"{path}: selected line excerpts only; all lines outside {ranges} are omitted, including surrounding repository context. Original file has {len(lines)} lines / {len(raw)} UTF-8 bytes.")
            else:
                notes.append(f"{path}: complete baseline file ({len(lines)} lines).")
            for start, end in ranges:
                excerpt = "".join(lines[start - 1:end])
                excerpt_raw = excerpt.encode("utf-8")
                if byte_count + len(excerpt_raw) > LIMIT:
                    raise ValueError(f"{task_id}: selected sources exceed {LIMIT} UTF-8 bytes")
                index = len(sources) + 1
                sources.append({"id": f"source_{index:02d}", "path": path, "url": url,
                                "start_line": start, "end_line": end,
                                "text": excerpt, "sha256": hashlib.sha256(excerpt_raw).hexdigest()})
                byte_count += len(excerpt_raw)
        if sources:
            notes.append("Selected baseline files/excerpts only; this is not a whole-repository context. Any documented examples are original source text, not benchmark gold tests.")
        if not SELECTIONS.get(task_id):
            notes.append("No issue-only path selection has yet been recorded.")
        license_url = f"https://raw.githubusercontent.com/{repo}/{commit}/LICENSE"
        with urllib.request.urlopen(license_url, timeout=45) as response:
            license_raw = response.read()
        license_record = {"task_id": task_id, "repo": repo, "base_commit": commit,
                          "license_path": "LICENSE", "license_url": license_url,
                          "text": license_raw.decode("utf-8"),
                          "sha256": hashlib.sha256(license_raw).hexdigest()}
        license_manifest = outdir / "license_manifest.json"
        licenses = json.loads(license_manifest.read_text(encoding="utf-8")) if license_manifest.exists() else []
        licenses = [row for row in licenses if row["task_id"] != task_id] + [license_record]
        license_manifest.write_text(json.dumps(licenses, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        notes.append(f"Baseline license at {license_url}; exact license text/hash are in license_manifest.json (separate provenance, excluded from source_bytes).")
        record = {"task_id": task_id, "repo": repo, "base_commit": commit,
                  "problem_statement": task["problem_statement"], "sources": sources,
                  "retrieval": {"basis": "issue_only", "strategy": "Select paths from explicit issue references or issue-named symbols; validate inferred standard module paths against baseline source definitions. Fetch raw at base_commit; retain complete short files or explicitly enumerated line excerpts. Preserve UTF-8 source text exactly.",
                                "source_bytes": byte_count, "notes": notes},
                  "available": bool(sources)}
        (outdir / (task_id + ".json")).write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"task_id": task_id, "available": bool(sources), "source_bytes": byte_count, "paths": [s["path"] for s in sources]}), flush=True)
    manifest = []
    for path in sorted(outdir.glob("*.json")):
        if path.name == "source_manifest.json":
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict) or "task_id" not in record:
            continue
        manifest.append({"task_id": record["task_id"], "repo": record["repo"], "base_commit": record["base_commit"],
                         "available": record["available"], "source_bytes": record["retrieval"]["source_bytes"],
                         "sources": [{k: source[k] for k in ("id", "path", "url", "start_line", "end_line", "sha256")} for source in record["sources"]]})
    (outdir / "source_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
