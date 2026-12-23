"""Create the role-only office scoring projection without labels or full database state."""

from concurrent.futures import ThreadPoolExecutor
import importlib.util

from register import HERE, EXP, read, require, seal, sha
from public_view import project, WRITER_SHA


PUB = "b5dee207ac4ab2a23eef91f7c07f1efae0d27f4e7e54340b80bcbb741a576497"
FETCH_SOURCE = EXP / "scale_v52_dev/crm_intake/support_audit/native.py"
CENSUS = EXP / "scale_v51_dev/source/metadata.json"
OUT = HERE / "query_material"


def prepare():
    registration = HERE / "registration.lock.json"
    files = read(registration)["files"]
    for name, expected in files.items():
        require(sha(HERE / name) == expected, "Registered role file drift")
    require(sha(HERE / "public_view.py") == PUB, "Common role projection changed")
    require(read(CENSUS)["pinned_sources"]["run_bench.py"]["sha256"] == WRITER_SHA,
            "Clock prefix not tied to published writer")
    spec = importlib.util.spec_from_file_location("v53_passive_archive_fetch", FETCH_SOURCE)
    fetcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fetcher)
    route = read(HERE / "assignments/query_material.json")
    require(len({r["task"] for r in route["rows"]}) == len(route["rows"]) == 18 and all(r["slot"] == "Q1" for r in route["rows"]),
            "Wrong scoring role lane")

    def get(row):
        raw = fetcher.fetch(route["repo"], route["revision"], row["source"])
        packet, proof = project(row["task"], "Q1", raw, row["source"])
        name = f"packets/{row['task']}.json"
        seal(OUT / name, packet)
        return {**proof, "packet": name, "packet_sha256": sha(OUT / name)}

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(get, route["rows"]))
    require(len({r["source_sha256"] for r in rows}) == 18, "Repeated scoring episode")
    seal(OUT / "manifest.json", {"registration_sha256": sha(registration), "rows": rows,
                                 "source_bytes": sum(r["source_bytes"] for r in rows),
                                 "role_scope": "Q1 scoring public projection without labels or state snapshots"})
    seal(OUT / "delivery.lock.json", {
        "registration_sha256": sha(registration),
        "files": {n: sha(OUT / n) for n in ["manifest.json", *(r["packet"] for r in rows)]},
        "source_code_sha256": {str(p.relative_to(EXP)): sha(p) for p in (FETCH_SOURCE, HERE / "public_view.py", HERE / "query_lane.py")},
    })
    print(sha(OUT / "delivery.lock.json"), len(rows), sum(r["event_count"] for r in rows), flush=True)


if __name__ == "__main__":
    prepare()
