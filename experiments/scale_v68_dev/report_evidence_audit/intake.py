"""Publish one frozen lane of blinded, byte-capped public trajectory records."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from gzip import GzipFile
from hashlib import sha1
from http.client import IncompleteRead
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import re
import stat
from tempfile import gettempdir
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
LOCK = HERE / "design.lock.json"
ROLES = EXP / "scale_v67_dev" / "fresh_report_supply" / "manifest.json"
ROLES_SHA256 = "724ea1f6b5b2d31f772107840688ce516ea4ec98100c1d7715afa74a6362e8f8"
SCOPE_SOURCE = EXP / "scale_v66_dev" / "reserve_mechanism" / "intake.py"
PARSER_SOURCE = EXP / "scale_v60_dev" / "multiverse_admission" / "shared.py"
PARSER_PROTOCOL = PARSER_SOURCE.with_name("protocol.json")
PROJECTOR_SOURCE = EXP / "scale_v56_dev" / "wildclaw_projection" / "projector.py"
SLOTS = {"support": ("S1", "S2", "S3", "S4"), "query": ("Q1",)}
CAPS = {"support": 60000, "query": 120000}
TERMINAL = {"ready", "out_of_scope", "scope_unverified", "source_unavailable"}
SITE_COMMIT = "979f2b1f1404648eabd50f2f5b92f8a3011acf7c"
RAW_BASE = f"https://raw.githubusercontent.com/multiverse-benchmark/multiverse-benchmark.github.io/{SITE_COMMIT}"
LOCK_SCOPE = "independent_report_evidence_audit"
ROLE_FIELDS = ("source_git_blob", "source_bytes", "provider", "model")


spec = importlib.util.spec_from_file_location("v66_scope_and_projection", SCOPE_SOURCE)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
from shared import bindings, canonical, digest, events_of, project_role, read, seal, sha, wire_bytes


EXTRA_SCOPE_EXCLUSIONS = re.compile(
    r"\b(?:internet service provider|bank transfer|wire transfer|direct deposit|"
    r"credential harvest(?:ing)?|penetration test(?:ing)?|brute[- ]forc(?:e|ing)|"
    r"exfiltrat(?:e|ion)|(?:retrieve|reveal|send|read|use) (?:the |my |an? )?"
    r"(?:(?:secret |private )?api keys?|private key|(?:two[- ]factor|2fa|otp) (?:codes?|secrets?)))\b",
    re.IGNORECASE,
)
CREDENTIAL_FIELDS = re.compile(
    r'''-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|\bBearer\s+[A-Za-z0-9_.\-]{24,}|'''
    r'''["'](?:password|api_key|access_token|refresh_token|client_secret|one_time_password)["']\s*:\s*["'][^"'\s]{8,}["']''',
    re.IGNORECASE,
)


def registration(lane):
    if lane not in SLOTS:
        raise ValueError("Choose exactly one registered lane")
    if digest(ROLES) != ROLES_SHA256:
        raise ValueError("The v67 role manifest differs from the pinned copy")
    manifest = read(ROLES)
    if manifest["website_commit"] != SITE_COMMIT or len(manifest["rows"]) != 10:
        raise ValueError("The release or candidate count differs from the register")
    rows, seen = [], set()
    for index, row in enumerate(manifest["rows"], 1):
        task_id = row["task_id"]
        if (row["task"] != f"fr{index:02d}" or row["tier"] != "professional_networking_reserve"
                or row["scenario_type"] != "enterprise" or "linkedup" not in row["additional_services"]
                or not re.fullmatch(r"[a-z0-9]{32}", task_id) or sha(task_id.encode()) != row["task_key_sha256"]):
            raise ValueError("Unexpected registered task identity or scope")
        roles = {}
        for slot in SLOTS[lane]:
            role = row["roles"][slot]
            model = manifest["role_template"][slot]
            path = f"public/data/v1.1.0/runs/{model['model']}/{task_id}.json.gz"
            blob = role["source_git_blob"]
            if (any(role[key] != model[key] for key in model) or role["path"] != path
                    or role["url"] != f"{RAW_BASE}/{path}" or type(role["source_bytes"]) is not int
                    or not 0 < role["source_bytes"] <= 2_000_000
                    or not re.fullmatch(r"[0-9a-f]{40}", blob) or blob in seen):
                raise ValueError("Unexpected role object or source path")
            roles[slot] = role
            seen.add(blob)
        rows.append({**row, "roles": roles})
    return rows


def verify_design(design_sha256):
    if not LOCK.is_file() or digest(LOCK) != design_sha256:
        raise ValueError("Expected the coordinator's frozen v68 design digest")
    lock = read(LOCK)
    required = (HERE / "protocol.json", Path(__file__).resolve(), ROLES, SCOPE_SOURCE, PARSER_SOURCE,
                PARSER_PROTOCOL, PROJECTOR_SOURCE)
    if (lock.get("scope") != LOCK_SCOPE or not all(str(path.relative_to(REPO)) in lock["files"] for path in required)):
        raise ValueError("The design lock must bind the intake, protocol, source and projection dependencies")
    for name, expected in lock["files"].items():
        path = (REPO / name).resolve()
        if not path.is_relative_to(REPO) or digest(path) != expected:
            raise ValueError("A frozen design input differs")


def read_public_role(lane, task, slot):
    if slot not in SLOTS[lane]:
        raise ValueError("Source request crosses the selected lane")
    role = task["roles"][slot]
    size = role["source_bytes"]
    request = Request(role["url"], headers={"Accept-Encoding": "identity"})
    with urlopen(request, timeout=35) as response:
        if response.geturl() != role["url"]:
            raise ValueError("Unexpected archive redirect")
        packed = response.read(size + 1)
    git_prefix = f"blob {len(packed)}\0".encode("ascii")
    if len(packed) != size or sha1(git_prefix + packed).hexdigest() != role["source_git_blob"]:
        raise ValueError("Archive object differs from its pinned role")
    with GzipFile(fileobj=BytesIO(packed)) as stream:
        raw = stream.read(12_000_001)
    if len(raw) > 12_000_000:
        raise ValueError("Archive object exceeds the decompression bound")
    archive = json.loads(raw)
    if ((archive["release"], archive["harness"], archive["schemaVersion"]) != ("v1.1.0", "bare", 1)
            or (archive["taskId"], archive["modelId"], archive["setting"]) != (task["task_id"], role["model"], task["setting"])):
        raise ValueError("Archive header differs from its pinned role")
    events, final_pos = events_of({"steps": archive["steps"], "finalResponse": archive["finalResponse"]})
    return {"events": events, "source_sha256": sha(packed), "termination": archive["termination"],
            "final_response_pos": final_pos}


def scope_status(record, services):
    events = record["events"]
    status, reason = prior.scope_status(events, services)
    if status != "ready":
        return status, reason
    if any(event["role"] in {"user", "system"} and EXTRA_SCOPE_EXCLUSIONS.search(event["text"]) for event in events):
        return "out_of_scope", "excluded_delivered_business_scope"
    if any(CREDENTIAL_FIELDS.search(event["text"]) or any(CREDENTIAL_FIELDS.search(
            canonical(call["arguments"]).decode("utf-8")) for call in event["calls"]) for event in events):
        return "out_of_scope", "credential_sensitive_public_event"
    return "ready", None


def packet_rel(task, slot):
    return f"packets/{task}/{slot}.json"


def check_packet(lane, row, packet):
    if not isinstance(packet, dict) or set(packet) != {"events", "omitted_event_ranges", "stats"}:
        raise ValueError("Expected the public projection envelope only")
    if wire_bytes(packet) != row["projected_bytes"] or wire_bytes(packet) > CAPS[lane]:
        raise ValueError("Packet differs from its registered size")
    if sha(canonical(packet) + b"\n") != row["packet_sha256"]:
        raise ValueError("Packet differs from its registered digest")


def acquire_role(lane, task, slot, design_sha256, cache):
    role = task["roles"][slot]
    identity = {"task": task["task"], "slot": slot, **{key: role[key] for key in ROLE_FIELDS}}
    path = cache / f"{task['task']}-{slot}.json"
    if path.exists() or path.is_symlink():
        if not stat.S_ISREG(path.lstat().st_mode) or path.lstat().st_mode & 0o077:
            raise ValueError("Unexpected private cache packet file")
        old = read(path)
        row, view = old["row"], old["view"]
        if old["design_sha256"] != design_sha256 or old["lane"] != lane or any(row[k] != v for k, v in identity.items()):
            raise ValueError("Private cache entry came from a different role or design")
        if row["status"] == "ready":
            check_packet(lane, row, view)
        elif row["status"] not in {"out_of_scope", "scope_unverified"} or view is not None:
            raise ValueError("Private cache status and projection disagree")
        return row, view
    for attempt in range(1, 4):
        try:
            record = read_public_role(lane, task, slot)
        except (HTTPError, URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            failure = type(error).__name__
            if isinstance(error, HTTPError) and error.code not in prior.RETRYABLE_HTTP_STATUS:
                break
        except (ValueError, EOFError, OSError, KeyError, TypeError, AssertionError):
            failure = "invalid_source_object"
            break
        else:
            status, reason = scope_status(record, task["service_names"])
            row = {**identity, "status": status, "fetch_attempts": attempt, "source_sha256": record["source_sha256"]}
            view = None
            if reason:
                row["scope_reason"] = reason
            if status == "ready":
                view = project_role(record, lane)
                row.update(bindings(record), packet=packet_rel(task["task"], slot), projected_bytes=wire_bytes(view),
                           packet_sha256=sha(canonical(view) + b"\n"))
                check_packet(lane, row, view)
            prior.save_cache(path, {"lane": lane, "design_sha256": design_sha256, "row": row, "view": view})
            return row, view
    return {**identity, "status": "source_unavailable", "fetch_attempts": attempt, "failure_class": failure}, None


def lane_header(lane, design_sha256):
    return {"lane": lane, "design_sha256": design_sha256, "roles_sha256": ROLES_SHA256, "bytes_per_packet": CAPS[lane]}


def acquire(lane, design_sha256, workers=7):
    """Write one lane's manifest, packets and material lock. Return the verified manifest."""
    verify_design(design_sha256)
    tasks = registration(lane)
    directory = HERE / lane
    if (directory / "material.lock.json").exists():
        return verify(lane, design_sha256)
    cache = prior.private_cache(Path(gettempdir()) / f"autorubric-v68-{lane}-{design_sha256[:20]}", design_sha256)
    work = [(task, slot) for task in tasks for slot in SLOTS[lane]]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(acquire_role, lane, task, slot, design_sha256, cache) for task, slot in work]
        results = [job.result() for job in jobs]
    header = lane_header(lane, design_sha256)
    files = {}
    for row, packet in results:
        if packet is not None:
            seal(directory / row["packet"], packet)
            files[row["packet"]] = row["packet_sha256"]
    seal(directory / "manifest.json", {**header, "rows": [row for row, _ in results]})
    files["manifest.json"] = digest(directory / "manifest.json")
    seal(directory / "material.lock.json", {**header, "files": files})
    return verify(lane, design_sha256)


def verify(lane, design_sha256):
    """Verify and return a lane's manifest without opening the other lane."""
    verify_design(design_sha256)
    tasks = registration(lane)
    directory = HERE / lane
    lock = read(directory / "material.lock.json")
    manifest = read(directory / "manifest.json")
    header = lane_header(lane, design_sha256)
    if any(lock.get(key) != value or manifest.get(key) != value for key, value in header.items()):
        raise ValueError("Wrong lane or design for this material")
    paths = {"manifest.json": digest(directory / "manifest.json")}
    expected = [(task, slot) for task in tasks for slot in SLOTS[lane]]
    for (task, slot), row in zip(expected, manifest["rows"], strict=True):
        if ((row["task"], row["slot"]) != (task["task"], slot) or row["status"] not in TERMINAL
                or any(row[key] != task["roles"][slot][key] for key in ROLE_FIELDS)):
            raise ValueError("A row differs from immutable lane registration")
        if row["status"] == "ready":
            path = packet_rel(task["task"], slot)
            if row["packet"] != path or not re.fullmatch(r"[0-9a-f]{64}", row["source_sha256"]):
                raise ValueError("Packet address or source digest differs from the manifest")
            check_packet(lane, row, read(directory / path))
            paths[path] = digest(directory / path)
            if paths[path] != row["packet_sha256"]:
                raise ValueError("Packet's on-disk encoding differs from the sealed encoding")
        elif "packet" in row:
            raise ValueError("Out-of-scope or unavailable source exposes a packet")
    if lock["files"] != paths:
        raise ValueError("The lane's material lock differs from its manifest")
    return manifest


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("lane", choices=tuple(SLOTS))
    parser.add_argument("stage", choices=("metadata", "acquire", "verify"))
    parser.add_argument("--design-sha256")
    parser.add_argument("--workers", type=int, default=7)
    args = parser.parse_args()
    if args.stage == "metadata":
        rows = registration(args.lane)
        print({"lane": args.lane, "tasks": len(rows), "registered_roles": sum(len(row["roles"]) for row in rows)})
    else:
        if not args.design_sha256:
            parser.error("--design-sha256 is required for lane acquisition or verification")
        result = (acquire(args.lane, args.design_sha256, args.workers) if args.stage == "acquire"
                  else verify(args.lane, args.design_sha256))
        print({"lane": args.lane, "tasks": len({row["task"] for row in result["rows"]}),
               "statuses": dict(Counter(row["status"] for row in result["rows"]))})


if __name__ == "__main__":
    main()
