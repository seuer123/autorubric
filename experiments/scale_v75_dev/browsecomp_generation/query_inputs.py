"""Build private document-aware Q1 packets for the fixed 24 BrowseComp calibration rows."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import stat
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V72 = EXP / "scale_v72_dev/browsecomp_identity"
V73 = EXP / "scale_v73_dev/browsecomp_calibration"
V74 = EXP / "scale_v74_dev/browsecomp_pair_pilot"
ROSTER = V72 / "calibration/query.json"
PRIOR = V73 / "query"
LANE = HERE / "query_document_aware"
SCHEMA = "browsecomp_calibration_query_document_aware_v1"
CAP = 36_000
ALIASES = tuple(f"bcp_cal{i:03}" for i in range(1, 25))
PINS = {
    ROSTER: "94cd3b21461f0c531acfc2bf892515dcb2a0789debc6ef2702b90c109d94fdfb",
    V72 / "candidate_index.py": "01aa993983e8429b1f2b270e0d0ef4225dee1f1b6cc5a8a3ddadd1fa8fdc0bf3",
    V72 / "verified_addresses.json": "88f0553d03386ff863e056145c0456106251ea6565ab700412513f9eb3692ecb",
    EXP / "scale_v71_dev/dynamic_calibration/intake.py": "15b4444a6a7985c8772782f2cd70f287192a093551925d2cdd5993dc8a50f875",
    V73 / "intake.py": "bd41a9112fc0f520be8c0ca6fa833f13dd4922c042266a698b33bbbdad1fe511",
    PRIOR / "manifest.json": "caba83ec966f2d5b4b310d941f7be2bb13b600d9c1233eba936815821c270ffd",
    PRIOR / "material.lock.json": "14be8889590315cb370c842e320d3312ca253583f31f0f7c6ccfa7504cc8d39d",
    PRIOR / "terminal/material.lock.json": "f3f41e0a9c2aafffe4e730f93aade423f189ea630270ee3bb69b4f0e32d9705c",
    V74 / "support_intake.py": "88f7cfdb7133f27a628ef326f552de1fed2ba6e05a1bd9ee1c5b801434bdbd91",
    V74 / "document_projection.py": "43ff8f771e2b58f0c4db3f058efe10f9134722c286f26a9c9168c9ea44116335",
}


def digest(raw):
    return sha256(raw).hexdigest()


def checked(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def secure_read(path):
    checked(path.resolve() == path and stat.S_ISREG(path.lstat().st_mode)
            and stat.S_IMODE(path.stat().st_mode) == 0o600, "Nonprivate or nonregular packet")
    return path.read_bytes()


def packet_path(task):
    return f"packets/{task}/Q1.json"


def dependencies():
    for path, expected in PINS.items():
        checked(digest(path.read_bytes()) == expected, f"Frozen source changed: {path.name}")
    parser = runpy.run_path(str(V73 / "intake.py"))
    registry, _ = parser["registration"]()
    previous = json.loads((PRIOR / "manifest.json").read_bytes())
    checked(tuple(x["task_alias"] for x in registry["rows"]) == ALIASES
            and tuple(x["task"] for x in previous["rows"]) == ALIASES
            and previous["slot"] == "Q1" and previous["counts"] == {"ready": 24},
            "Only the 24 frozen, previously opened Q1 records are eligible")
    source = runpy.run_path(str(V72 / "candidate_index.py"))
    support_code = runpy.run_path(str(V74 / "support_intake.py"))
    doc = runpy.run_path(str(V74 / "document_projection.py"))
    sensitive = runpy.run_path(str(parser["SCOPE"]))["sensitive"]
    checked(doc["CAP"] == CAP, "Frozen byte cap changed")
    doc["render"].__globals__["SCHEMA"] = SCHEMA  # Isolated function namespace; no source changes.
    return registry, previous, parser, source, support_code, doc, sensitive


def check_blocks(packet, native_events, bindings):
    native = {e["pos"]: e for e in native_events}
    positions = [e["pos"] for e in packet["events"]]
    checked(positions == sorted(set(positions)) and set(positions) <= native.keys(), "Native order changed")
    checked(set(native) - set(positions) == set(packet["omitted_public_positions"]), "Incomplete omission ledger")
    for event in packet["events"]:
        pos = event["pos"]
        checked((event["role"], event["surface"]) == (native[pos]["role"], native[pos]["surface"]), "Native role changed")
        if "calls" in event:
            checked(event["calls"] == native[pos].get("calls"), "Authored call or call order changed")
        blocks = event.get("document_excerpt_blocks", [])
        if not blocks:
            continue
        checked(pos in bindings and bindings[pos] in positions and "text_withheld" not in event,
                "Excerpt lost its native call/receipt binding")
        text = native[pos]["text"]
        checked(event["receipt_header"] == text[:event["receipt_header_end"]], "Receipt header drift")
        identity = digest(text.encode())
        for block in blocks:
            checked(block["receipt_sha256"] == identity and block["header"] == text[block["header_start"]:block["header_end"]],
                    "Document header drift")
            end = block["header_end"]
            for span in block["excerpts"]:
                checked(end <= span["start"] < span["end"] and span["text"] == text[span["start"]:span["end"]],
                        "Document excerpt is not an exact ordered native substring")
                end = span["end"]


def context():
    return {"schema": SCHEMA, "slot": "Q1", "registered_tasks": len(ALIASES), "packet_cap_bytes": CAP,
            "inputs": {str(path.relative_to(EXP)): sha for path, sha in PINS.items()},
            "preparer_sha256": digest(Path(__file__).read_bytes()),
            "source_read_policy": "Only the exact Q1 byte ranges of the 24 preregistered calibration rows",
            "projection": "v74 document-aware native-fragment selection; original question and v73 terminal binding preserved"}


def acquire():
    if LANE.exists() or LANE.is_symlink():
        return verify()
    registry, prior, parser, source, base, doc, sensitive = dependencies()
    pin = source["read_pin"]()["Q1"]
    checked(pin["lfs_sha256"] == prior["archive_sha256"] and pin["bytes"] == prior["archive_bytes"]
            and registry["archive_revision"] == source["REVISION"] == prior["revision"], "Q1 archive pin mismatch")
    prior_files = json.loads((PRIOR / "material.lock.json").read_bytes())["files"]
    terminal_files = json.loads((PRIOR / "terminal/material.lock.json").read_bytes())["files"]
    cache = source["CACHE"]
    checked(cache.resolve() == cache and stat.S_IMODE(cache.stat().st_mode) == 0o700, "Unexpected archive cache")
    archive = cache / "Q1.jsonl"
    fd = os.open(archive, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    os.umask(0o077)
    with os.fdopen(fd, "rb") as stream, TemporaryDirectory(dir=HERE, prefix=".query-build-") as stage:
        info = os.fstat(stream.fileno())
        checked(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600 and info.st_uid == os.getuid()
                and info.st_nlink == 1 and info.st_size == pin["bytes"], "Invalid private Q1 archive")
        root = Path(stage) / LANE.name
        root.mkdir(mode=0o700)
        rows, files = [], {}
        for registration, old in zip(registry["rows"], prior["rows"], strict=True):
            task = registration["task_alias"]
            checked(set(registration["roles"]) == {"Q1"} and task == old["task"], "Unexpected lane or alias")
            addr = registration["roles"]["Q1"]
            prompt_sha = registration["question_sha256"]
            checked(old["status"] == "ready" and old["question_sha256"] == prompt_sha
                    and old["source"] == {k: addr[k] for k in old["source"]}
                    and 0 <= addr["offset"] < addr["offset"] + addr["bytes"] <= info.st_size,
                    "Address outside locked Q1 calibration roster")
            checked(old["packet"] == f"packets/{task}.json" and old["packet_sha256"] == prior_files[old["packet"]],
                    "Previous Query packet is not sealed")
            old_raw = secure_read(PRIOR / old["packet"])
            checked(digest(old_raw) == old["packet_sha256"], "Previous Query packet changed")
            baseline = json.loads(old_raw)
            terminal_raw = secure_read(PRIOR / "terminal" / old["packet"])
            checked(digest(terminal_raw) == terminal_files[old["packet"]], "Prior delivered terminal packet changed")
            old_terminal = json.loads(terminal_raw)
            checked(old_terminal["question"] == baseline["question"] and old_terminal["task"] == task,
                    "Prior Query / terminal surfaces disagree")
            raw = os.pread(stream.fileno(), addr["bytes"], addr["offset"])
            checked(len(raw) == addr["bytes"] and digest(raw) == addr["row_sha256"], "Wrong Q1 source row")

            def render(p, alias, lane, question, events, private, final, address):
                checked(alias == task and lane == "Q1" and question == baseline["question"] and final == old_terminal["final"],
                        "Native question or delivered terminal differs from the v73 packet")
                final = {**final, "text": final.get("text")}
                packet, payload = doc["render"](base, p, alias, lane, question, events, private, final, address)
                check_blocks(packet, events, base["bound_receipts"](events))
                return packet, payload

            base["project"].__globals__["bounded_packet"] = render
            packet, payload = base["project"](parser, sensitive, raw, task, "Q1", prompt_sha, addr)
            name = packet_path(task)
            base["save"](root / name, payload)
            files[name] = digest(payload)
            rows.append({"task": task, "slot": "Q1", "status": "ready", "question_sha256": prompt_sha, "packet": name,
                         "packet_sha256": files[name], "bytes": len(payload), "stats": packet["stats"],
                         "terminal_status": packet["final"]["status"], "prior_packet_sha256": old["packet_sha256"],
                         "native_row_sha256": addr["row_sha256"]})
        metadata = context()
        manifest = canonical({**metadata, "rows": rows, "counts": doc["totals"](rows)})
        base["save"](root / "manifest.json", manifest)
        files["manifest.json"] = digest(manifest)
        base["save"](root / "material.lock.json", canonical({**metadata, "files": files}))
        root.rename(LANE)
    return verify()


def verify():
    _, prior, _, _, base, doc, _ = dependencies()
    checked(LANE.resolve() == LANE and stat.S_IMODE(LANE.stat().st_mode) == 0o700, "Invalid sealed Query lane")
    mraw = secure_read(LANE / "manifest.json")
    manifest = json.loads(mraw)
    lock = json.loads(secure_read(LANE / "material.lock.json"))
    ctx = context()
    checked(all(manifest.get(k) == v and lock.get(k) == v for k,v in ctx.items()), "Query dependency seal changed")
    files = {"manifest.json": digest(mraw)}
    rows = manifest["rows"]
    checked(tuple(r["task"] for r in rows) == ALIASES and manifest["counts"] == doc["totals"](rows),
            "Query roster or summary changed")
    for r, old in zip(rows, prior["rows"], strict=True):
        name = packet_path(r["task"])
        checked(r["slot"] == "Q1" and r["status"] == "ready" and r["packet"] == name and r["prior_packet_sha256"] == old["packet_sha256"]
                and r["native_row_sha256"] == old["source"]["row_sha256"], "Invalid Query packet provenance")
        payload = secure_read(LANE / name)
        packet = json.loads(payload)
        files[name] = digest(payload)
        checked(files[name] == r["packet_sha256"] and 0 < len(payload) == r["bytes"] <= CAP and packet["stats"] == r["stats"]
                and packet["task"] == r["task"] and packet["slot"] == "Q1" and packet["schema"] == SCHEMA
                and digest(packet["question"].encode()) == r["question_sha256"] == old["question_sha256"]
                and packet["final"]["status"] == r["terminal_status"] == old["terminal_status"]
                and ((packet["final"]["status"] == "verified") == isinstance(packet["final"]["text"], str)),
                "Invalid Query packet invariants")
        checked(set(packet) == {"schema", "task", "slot", "question", "events", "final", "termination",
                                "omitted_private_positions", "omitted_public_positions", "stats"},
                "Unexpected packet fields")
        positions = [e["pos"] for e in packet["events"]]
        checked(positions == sorted(set(positions)), "Unordered native event positions")
        bindings = base["bound_receipts"](packet["events"])
        checked(all(e["pos"] in bindings for e in packet["events"] if e.get("document_excerpt_blocks")),
                "Unbound document evidence")
    checked(lock["files"] == files, "Query seal is incomplete")
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify-only", action="store_true")
    args = p.parse_args()
    try:
        sealed = (verify if args.verify_only else acquire)()
    except (OSError, IndexError, KeyError, TypeError, ValueError, RecursionError) as error:
        p.exit(1, f"Query preparation failed: {type(error).__name__}: {error}\n")
    print(json.dumps(sealed["counts"], sort_keys=True))
