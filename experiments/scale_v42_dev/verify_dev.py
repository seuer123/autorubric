"""Offline check of the completed six-task comparison and its stage boundaries."""

from collections import Counter, defaultdict
import json
from pathlib import Path

import selector


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ARMS = {"random", "coverage", "same_pair", "candidate"}


def read(path):
    return json.loads(path.read_bytes())


def verify():
    for name in ("design", "generation", "evaluation_inputs", "predictions", "dev_analysis"):
        for filename, expected in read(HERE / f"{name}.lock.json")["files"].items():
            path = REPO / filename
            assert selector.digest(path.read_bytes()) == expected, str(path)

    for phase, index_name, id_key in [("gen", "gen_index", "gen_id"), ("score", "score_index", "score_id")]:
        seen = defaultdict(set)
        limits = []
        for row in read(HERE / f"{index_name}.json"):
            seen[row["task"]].add(row["arm"])
            ident = row[id_key]
            if ident is None:
                continue
            preflight = read(HERE / "preflight" / phase / f"{ident}.json")
            if preflight["status"] == "oversize":
                assert preflight["prompt_utf8_bytes"] > 160000
                continue
            packet = read(HERE / f"{phase}_inputs" / f"{ident}.json")
            data = json.dumps({k: v for k, v in packet.items() if k != "instruction"}, ensure_ascii=False, separators=(",", ":"))
            prompt = packet["instruction"] + "\n<protocol_data>\n" + data + "\n</protocol_data>"
            limits.append(len(prompt.encode()))
            assert limits[-1] == preflight["prompt_utf8_bytes"] <= 160000
        assert len(seen) == 6 and all(arms == ARMS for arms in seen.values())
        print(phase, min(limits), max(limits), "bytes")

    packets = defaultdict(dict)
    for row in read(HERE / "gen_index.json"):
        packets[row["task"]][row["arm"]] = read(HERE / "gen_inputs" / f"{row['gen_id']}.json")
    for variants in packets.values():
        a, b = variants["same_pair"], variants["candidate"]
        assert a["input"] == b["input"] and a["support"] == b["support"]
        for index in b["evidence_index"]:
            support = next(s for s in b["support"] if s["id"] == index["history"])
            ids = {i: (role, data) for i, role, data in support["events"]}
            for call, receipt in zip(index["calls"], index["receipts"], strict=True):
                assert ids[call][0] == "call" and ids[receipt][0] == "tool" and ids[receipt][1]["for"] == call
    common = defaultdict(set)
    for row in read(HERE / "score_index.json"):
        common[row["task"]].add(row["common_scoring_context"])
    assert all(len(s) == 1 for s in common.values())
    joined = read(HERE / "development_results.json")["rows"]
    assert len(joined) == len({(r["task"], r["arm"], r["endpoint"]) for r in joined}) == 48
    for arm in ARMS:
        assert Counter(r["reference"] for r in joined if r["arm"] == arm) == Counter(satisfied=6, unknown=5, not_applicable=1)
    print("Verified sealed stages, 48 score positions, same-pair input and native citation links.")


if __name__ == "__main__":
    verify()
