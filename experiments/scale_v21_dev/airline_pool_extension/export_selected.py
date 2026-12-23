"""As separately authorized, materialize only the nine frozen pools' actual selected unions."""
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.with_name("airline_prospective")))
import support as s


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def packed(doc):
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def main():
    comparison = json.loads((HERE / "comparison.json").read_bytes())
    base_sources = s.read(s.V14 / "source_manifest.json")["files"]
    extra_sources = s.read(s.V15 / "archive_inventory.json")["archives"]
    pinned = {r["path"]: r["sha256"] for r in [*base_sources, *extra_sources]}
    selected, projection, schedule = {}, {}, defaultdict(dict)
    for task, r in comparison["tasks"].items():
        chosen = {k:r["expanded"][k] for k in ("random", "coverage", "evidence")}
        chosen["changed"] = r["expanded"]["changed"]
        members = sorted(set(chosen["random"] + chosen["coverage"] + chosen["evidence"]))
        selected[task] = {**chosen, "selected_union": members}
        projection[task] = {}
        for slot in members:
            src = r["roles"][slot]
            path, pos = src["file"], src["position"]
            assert pos not in schedule[path]
            schedule[path][pos] = task, slot, src
    for path, tickets in schedule.items():
        raw = (s.CACHE / path).read_bytes()
        assert sha(raw) == pinned[path]
        doc = s.Document(raw)
        root = doc.fields()
        for position, span in enumerate(doc.array(root["simulations"])):
            if position not in tickets:
                continue
            task, slot, entry = tickets[position]
            fields = doc.fields(span[0])
            assert doc.scalar(fields["task_id"]) == task and doc.scalar(fields["id"]) == entry["record_id"]
            messages = s.public_messages(doc, fields["messages"])
            events, errors = s.visible(messages)
            assert not errors and s.digest(events) == entry["visible_sha256"]
            projection[task][slot] = s.projection(events, slot)
    for task, v in selected.items():
        assert sorted(projection[task]) == v["selected_union"]
    outputs = {"selection.json": {"tasks": selected, "all_changed_tasks": sorted(t for t in selected if selected[t]["changed"]),
                                 "comparison_sha256": sha((HERE / "comparison.json").read_bytes())},
               "selected_supports.json": projection}
    for name, data in outputs.items():
        b = packed(data)
        if "--verify" not in sys.argv:
            (HERE / name).write_bytes(b)
        assert (HERE / name).read_bytes() == b
        print(name, sha(b), len(b))
    print("selected union",len(projection), sum(map(len, projection.values())))
    assert len(projection) == 9 and sum(v["changed"] for v in selected.values()) == 2


if __name__ == "__main__":
    main()
