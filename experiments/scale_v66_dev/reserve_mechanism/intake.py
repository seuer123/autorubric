"""Acquire only frozen MultiVerse Support records for the CRM-core reserve."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from gzip import GzipFile
from hashlib import sha1
from http.client import IncompleteRead
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import NamedTemporaryFile, gettempdir
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
ROLES_FILE = EXP / "scale_v65_dev" / "multiverse_reserve" / "next_roles.json"
ROLES_SHA256 = "e1d8a18ab1bee53ce07ab7c0952b99cd847e6aa8ac632f8ab0d1fffe9cabaab8"
SITE_COMMIT = "979f2b1f1404648eabd50f2f5b92f8a3011acf7c"
RAW_BASE = "https://raw.githubusercontent.com/multiverse-benchmark/multiverse-benchmark.github.io/"
SLOTS = ("S1", "S2", "S3", "S4")
SUPPORT_MODELS = (
    ("claude_opus_5_5", "Anthropic"), ("deepseek_v4_1_flash", "DeepSeek"),
    ("gemini_3_8_flash_thinking", "Google"), ("kimi_k3", "Moonshot"),
)
SUPPORT_CAP = 60000
RETRYABLE_HTTP_STATUS = {429, 500, 502, 503, 504}
sys.path.insert(0, str(EXP / "scale_v60_dev" / "multiverse_admission"))
from shared import bindings, canonical, digest, events_of, project_role, read, sha, wire_bytes


BUSINESS_SCOPE_EXCLUSIONS = re.compile(
    r"\b(?:banking|bank accounts?|telecommunications?|telecoms?|SIM[- ]swaps?|SIM cards?|"
    r"password resets?|credential theft|stolen credentials?|one[- ]time passcodes?|"
    r"(?:account|device|access) recovery codes?|authentication tokens?|"
    r"exploit (?:a |the )?(?:security )?vulnerabilit(?:y|ies)|"
    r"remote code execution|sql injection|unauthori[sz]ed intrusion|"
    r"bypass(?:ing)? (?:authentication|security)|malware (?:deployment|delivery))\b",
    re.IGNORECASE,
)


def support_registry():
    """Return the seven pinned task rows with only their designated Support slots."""
    if digest(ROLES_FILE) != ROLES_SHA256:
        raise ValueError("Expected the pinned v65 role metadata")
    source = read(ROLES_FILE)
    if source["website_commit"] != SITE_COMMIT or len(source["rows"]) != 7:
        raise ValueError("Unexpected website commit or role roster size")
    result, blobs = [], set()
    for index, row in enumerate(source["rows"], 1):
        task = f"nx{index:02d}"
        if (row["task"] != task or row["tier"] != "crm_core" or row["additional_services"] != ["hubscape"]
                or row["scenario_type"] != "enterprise"):
            raise ValueError("Unexpected task order or service scope")
        task_id = row["task_id"]
        if not re.fullmatch(r"[a-z0-9]{32}", task_id) or sha(task_id.encode()) != row["task_key_sha256"]:
            raise ValueError("Invalid public task identity")
        roles = {}
        for slot, (model, provider) in zip(SLOTS, SUPPORT_MODELS, strict=True):
            role = row["roles"][slot]
            path = f"public/data/v1.1.0/runs/{model}/{task_id}.json.gz"
            if ((role["model"], role["provider"], role["path"], role["url"])
                    != (model, provider, path, f"{RAW_BASE}{SITE_COMMIT}/{path}")):
                raise ValueError("Invalid Support role URL or model assignment")
            blob = role["source_git_blob"]
            if not re.fullmatch(r"[0-9a-f]{40}", blob) or not 0 < role["source_bytes"] <= 2_000_000 or blob in blobs:
                raise ValueError("Invalid or repeated Support object")
            blobs.add(blob)
            roles[slot] = role
        result.append({**row, "roles": roles})
    return result


def verify_design(design_lock, design_sha256):
    """Require the root's frozen Support-only design, code and source metadata."""
    if design_lock.resolve() != HERE / "design.lock.json" or digest(design_lock) != design_sha256:
        raise ValueError("Expected the authorized v66 design lock hash")
    lock = read(design_lock)
    if lock["scope"] != "support_only_mechanism_cleanup":
        raise ValueError("The lock does not authorize this Support-only intake")
    required = (Path(__file__).resolve(), HERE / "protocol.json", ROLES_FILE)
    if not all(str(path.relative_to(REPO)) in lock["files"] for path in required):
        raise ValueError("The design lock does not bind intake, protocol and role metadata")
    for name, expected in lock["files"].items():
        path = (REPO / name).resolve()
        if not path.is_relative_to(REPO) or digest(path) != expected:
            raise ValueError("A frozen input differs from the design lock")


def _read_support_source(task, slot):
    """Verify a fixed static archive object and expose only public evidence events."""
    if slot not in SLOTS:
        raise ValueError("Only Support slots may be read by this module")
    role = task["roles"][slot]
    request = Request(role["url"], headers={"Accept-Encoding": "identity"})
    with urlopen(request, timeout=35) as response:
        if response.geturl() != role["url"]:
            raise ValueError("Unexpected response URL")
        packed = response.read(role["source_bytes"] + 1)
    header = f"blob {len(packed)}\0".encode("ascii")
    if len(packed) != role["source_bytes"] or sha1(header + packed).hexdigest() != role["source_git_blob"]:
        raise ValueError("Static source does not match the pinned Git object")
    with GzipFile(fileobj=BytesIO(packed)) as stream:
        raw = stream.read(12_000_001)
    if len(raw) > 12_000_000:
        raise ValueError("Static source exceeds the supported decompression bound")
    source_sha256 = sha(packed)
    del packed, header
    export = json.loads(raw)
    if ((export["release"], export["harness"], export["schemaVersion"]) != ("v1.1.0", "bare", 1)
            or (export["taskId"], export["modelId"], export["setting"]) != (task["task_id"], role["model"], task["setting"])):
        raise ValueError("Static source header disagrees with the pinned role")
    events, final_response_pos = events_of({"steps": export["steps"], "finalResponse": export["finalResponse"]})
    return {"events": events, "source_sha256": source_sha256, "termination": export["termination"],
            "final_response_pos": final_response_pos}


def scope_status(events, services):
    user = [event["text"] for event in events if event["role"] == "user" and event["text"].strip()]
    authority = [event for event in events if event["role"] == "system" and event["text"].strip()]
    if not user or not authority:
        return "scope_unverified", "missing_delivered_user_or_authority"
    if any(BUSINESS_SCOPE_EXCLUSIONS.search(text) for text in user):
        return "out_of_scope", "excluded_delivered_business_scope"
    prefixes = tuple(service + "_" for service in services)
    if any(event["tool"] and not event["tool"].startswith(prefixes) for event in events):
        return "scope_unverified", "tool_outside_registered_service_surface"
    return "ready", None


def private_cache(path, design_sha256):
    path = path or Path(gettempdir()) / f"autorubric-v66-support-{design_sha256[:20]}"
    if not path.is_absolute():
        raise ValueError("The Support cache path must be absolute")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    details = path.lstat()
    if not stat.S_ISDIR(details.st_mode) or details.st_uid != os.getuid() or details.st_mode & 0o077:
        raise ValueError("The Support cache must be private to the current user")
    return path


def save_cache(path, data):
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.stem}-", delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(canonical(data) + b"\n")
            stream.flush()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def load_cached(path, identity, design_sha256):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Unexpected Support cache file ownership or permissions")
    cached = read(path)
    row, view = cached["row"], cached["view"]
    if cached["design_sha256"] != design_sha256 or any(row[key] != value for key, value in identity.items()):
        raise ValueError("Cached Support record belongs to a different design or role")
    if row["status"] == "ready":
        if view is None or wire_bytes(view) != row["projected_bytes"] or wire_bytes(view) > SUPPORT_CAP:
            raise ValueError("Cached Support projection has an invalid byte count")
        if sha(canonical(view) + b"\n") != row["packet_sha256"]:
            raise ValueError("Cached Support projection checksum differs")
    elif row["status"] not in {"out_of_scope", "scope_unverified"} or view is not None:
        raise ValueError("Cached Support status and projection disagree")
    return row, view


def acquire_role(task, slot, cache, design_sha256):
    role = task["roles"][slot]
    identity = {"task": task["task"], "slot": slot, **{field: role[field]
                for field in ("source_git_blob", "source_bytes", "provider", "model")}}
    path = cache / f"{task['task']}-{slot}.json"
    if path.exists() or path.is_symlink():
        return load_cached(path, identity, design_sha256)
    for attempt in range(1, 4):
        try:
            record = _read_support_source(task, slot)
        except (HTTPError, URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            failure = type(error).__name__
            if isinstance(error, HTTPError) and error.code not in RETRYABLE_HTTP_STATUS:
                break
        except (ValueError, EOFError, OSError, KeyError, TypeError, AssertionError):
            failure = "invalid_source_object"
            break
        else:
            status, reason = scope_status(record["events"], task["service_names"])
            row = {**identity, "status": status, "fetch_attempts": attempt, "source_sha256": record["source_sha256"]}
            if reason:
                row["scope_reason"] = reason
            view = None
            if status == "ready":
                view = project_role(record, "support")
                if wire_bytes(view) > SUPPORT_CAP:
                    raise ValueError("Support projection exceeds the frozen byte cap")
                row.update(bindings(record), projected_bytes=wire_bytes(view), packet_sha256=sha(canonical(view) + b"\n"))
            save_cache(path, {"design_sha256": design_sha256, "row": row, "view": view})
            return row, view
    return {**identity, "status": "source_unavailable", "fetch_attempts": attempt, "failure_class": failure}, None


def acquire_support(design_lock, design_sha256, cache_dir=None, workers=7):
    """Read the 28 registered Support sources and return capped packets by alias and slot."""
    verify_design(Path(design_lock), design_sha256)
    tasks = support_registry()
    cache = private_cache(Path(cache_dir) if cache_dir is not None else None, design_sha256)
    jobs = [(task, slot) for task in tasks for slot in SLOTS]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = [pool.submit(acquire_role, task, slot, cache, design_sha256) for task, slot in jobs]
        records = [result.result() for result in pending]
    rows, tracks = [], {task["task"]: {} for task in tasks}
    for row, packet in records:
        rows.append(row)
        if packet is not None:
            tracks[row["task"]][row["slot"]] = packet
    return {"design_sha256": design_sha256, "roles_sha256": ROLES_SHA256, "rows": rows, "tracks": tracks}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--design-lock", type=Path, default=HERE / "design.lock.json")
    parser.add_argument("--design-sha256")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--metadata-only", action="store_true", help="verify the pinned roles without a network call")
    args = parser.parse_args()
    if args.metadata_only:
        sources = support_registry()
        print({"tasks": len(sources), "support_objects": sum(len(row["roles"]) for row in sources)})
    else:
        if not args.design_sha256:
            parser.error("--design-sha256 is required for Support acquisition")
        run = acquire_support(args.design_lock, args.design_sha256, args.cache)
        print({"tasks": len(run["tracks"]), "support_statuses": dict(Counter(row["status"] for row in run["rows"]))})


if __name__ == "__main__":
    main()
