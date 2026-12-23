"""Acquire the six admitted public source specifications without executing them."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1, sha256
import json
from pathlib import Path
import sys
from time import monotonic_ns, sleep
from urllib.parse import quote
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from register import HERE as STUDY, bind, digest, put, read, verify


def store(path, data):
    if path.exists():
        assert path.read_bytes() == data, path
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(data)


def obtain(job):
    task, repo, revision, entry, name = job
    root = HERE / "static" / task
    path = root / name
    url = f"https://raw.githubusercontent.com/{repo}/{revision}/{quote(entry['path'], safe='/')}"
    network = not path.exists()
    if network:
        for attempt in range(3):
            try:
                with urlopen(Request(url, headers={"User-Agent": "research-archive-verification"}), timeout=25) as response:
                    data = response.read(entry["bytes"] + 1)
                break
            except OSError:
                if attempt == 2:
                    raise
                sleep(attempt + 1)
    else:
        data = path.read_bytes()
    assert len(data) == entry["bytes"], entry["path"]
    assert sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == entry["git_blob"], entry["path"]
    store(path, data)
    return path, {"local_name": name, "source_url": url, "source_git_blob": entry["git_blob"],
                  "sha256": sha256(data).hexdigest(), "bytes": len(data), "downloaded_this_run": len(data) if network else 0}


def jobs(plan):
    for task in plan["tasks"]:
        local = task["opaque_task"]
        for entry in task["public_definition_directory_entries"]:
            yield local, plan["definition_repository"], plan["definition_revision"], entry, Path(entry["path"]).name
        release = task.get("same_key_released_task_spec")
        if release:
            yield local, plan["trajectory_repository"], plan["trajectory_revision"], release, "release_spec.json"


def comparison(folder):
    desc = folder / "description.md"
    candidate = folder / "release_spec.json"
    out = {"source_description_sha256": digest(desc), "harness_verifier_sha256": digest(folder / "verify.py"),
           "release_definition_available": candidate.exists()}
    if candidate.exists():
        released = read(candidate)
        harness_meta = read(folder / "meta.json")
        out.update({"release_instruction_available": isinstance(released.get("instruction"), str),
                    "release_verifier_available": isinstance(released.get("verify"), str),
                    "all_harness_metadata_fields_equal": all(released.get(k) == v for k, v in harness_meta.items()),
                    "instruction_matches_trimmed": str(released.get("instruction")).strip() == desc.read_text().strip(),
                    "verifier_matches_trimmed": str(released.get("verify")).strip() == (folder / "verify.py").read_text().strip()})
    return out


def acquire(expected):
    lock = STUDY / "exposure.lock.json"
    assert digest(lock) == expected
    verify(lock)
    published = HERE / "definitions.lock.json"
    if published.exists():
        verify(published)
        assert read(published)["exposure_lock_sha256"] == expected
        print("Verified sealed static artifacts", len(read(published)["tasks"]), flush=True)
        return
    plan = read(lock)
    assert len(plan["tasks"]) == 6
    start = monotonic_ns()
    with ThreadPoolExecutor(max_workers=6) as pool:
        all_files = list(pool.map(obtain, jobs(plan)))
    grouped = {task["opaque_task"]: [] for task in plan["tasks"]}
    for path, record in all_files:
        grouped[path.parent.name].append(record)
    tasks = {t: {"artifacts": items, **comparison(HERE / "static" / t)} for t, items in grouped.items()}
    links = [lock, Path(__file__), *(p for p, _ in all_files)]
    put(published, {"files": bind(links), "exposure_lock_sha256": expected, "tasks": tasks,
                    "new_download_bytes": sum(x["downloaded_this_run"] for _, x in all_files),
                    "wall_time_ns": monotonic_ns() - start,
                    "scope": "Static public task definitions and verifier source only. Never execute the verifier or expose its expected internals to projection or method generation."})
    print("Static proof definitions", len(tasks), "tasks and", len(all_files), "pinned files", digest(published), flush=True)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--sha256", required=True)
    acquire(p.parse_args().sha256)
