"""Role binding, immutable registration and shared byte projection for v58."""

from argparse import ArgumentParser
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
ROOT = EXP.parent
V55 = EXP / "scale_v55_dev" / "wildclaw_support"
V56 = EXP / "scale_v56_dev" / "wildclaw_projection"
V57 = EXP / "scale_v57_dev" / "compound_readback"
SLOTS = ("S1", "S2", "S3", "S4")
CLOCK = re.compile(r"^\[(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC\] ")
sys.path.insert(0, str(V56))
from projector import project, wire_bytes


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha(data):
    return sha256(data).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def read(path):
    return json.loads(path.read_bytes())


def seal(path, obj):
    payload = canonical(obj) + b"\n"
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f"Can only reproduce frozen file {path.name}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        out.write(payload)


def import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def dependencies():
    return (HERE / "protocol.json", HERE / "shared.py", HERE / "route.py",
            V56 / "next_transfer_reservation.json", V56 / "delivery.lock.json",
            V56 / "projector.py", V56 / "selector.py", V56 / "selector_protocol.json",
            V57 / "recover.py", V57 / "delivery.lock.json", V55 / "inspect_queries.py")


def lock_document():
    return {"files": {str(p.relative_to(ROOT)): digest(p) for p in dependencies()},
            "no_episode_inspection_at_registration": True, "reservation_roles": 25}


def freeze():
    frozen = read(V56 / "delivery.lock.json")
    assert digest(V56 / "next_transfer_reservation.json") == frozen["files"]["next_transfer_reservation.json"]
    reservation = read(V56 / "next_transfer_reservation.json")
    for row in reservation["roles"]:
        assert len({r["provider"] for r in row["roles"].values()}) == len(row["roles"]) == 5
    assert len(reservation["roles"]) == 5
    seal(HERE / "registration.lock.json", lock_document())


def registry():
    lock = HERE / "registration.lock.json"
    assert read(lock) == lock_document(), "The preregistered protocol or dependencies changed"
    return read(V56 / "next_transfer_reservation.json")["roles"]


def user_binding(events):
    users = [row["text"] for row in events if row["role"] == "user"]
    normalized = [CLOCK.sub("", user, count=1) for user in users]
    return {"whole_delivered_user_sha256": [sha(u.encode("utf-8")) for u in users],
            "normalized_user_sha256": [sha(u.encode("utf-8")) for u in normalized]}


def fetch(task, source):
    parser = import_file("v55_pinned_visible_events", V55 / "inspect_queries.py")
    role = {"model": source["model"], "rfilename": source["rfilename"],
            "blobId": source["source_git_blob"], "size": source["source_bytes"]}
    return parser.fetch({"task": task, "query": role})


def projected_role(record, lane):
    budget = read(HERE / "protocol.json")["budget"][f"{lane}_projection_bytes"]
    view = project(record["events"], budget, mode="mixed")
    assert wire_bytes(view) <= budget
    return view


if __name__ == "__main__":
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("command", choices=("freeze", "verify"))
    options = arg.parse_args()
    if options.command == "freeze":
        freeze()
    assert len(registry()) == 5
    print(digest(HERE / "registration.lock.json"))
