"""Verify all release bindings and decisive source facts; never read method outputs."""
import hashlib
import json
from collections import Counter
from pathlib import Path

REF = Path(__file__).resolve().parent
MAT = REF.parent / "materials"


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ref = load(REF / "natural.json")
    assert sha(MAT / "packets.sha256") == ref["packet_manifest_sha256"]
    for entry in (MAT / "packets.sha256").read_text().splitlines():
        expected, path = entry.split("  ", 1)
        assert sha(MAT / path) == expected, path
    split = load(MAT / "split.json")
    runs = load(MAT / "run_manifest.json")
    queries = {}
    valid_policy = {}
    all_keys = set()
    for task in split["selection"]:
        tid = task["task_id"]
        release = load(MAT / "scoring" / (tid + ".json"))
        gen = load(MAT / "generation" / (tid + ".json"))
        assert release["objective"] == gen["objective"]
        assert release["policy"] == gen["policy"] and release["endpoints"] == gen["endpoints"]
        for k in ("task_id", "trial", "model", "source_file", "source_index", "reward", "expected_actions"):
            assert all(k not in t for t in gen["support_pool"] + release["queries"])
        local = [r for r in runs if r["task_id"] == tid]
        s = [r for r in local if r["role"] == "support"]
        q = [r for r in local if r["role"] == "query"]
        assert sorted(Counter(r["model"] for r in s).values()) == [2, 2]
        assert sorted(Counter(r["model"] for r in q).values()) == [1, 1]
        assert set(r["trial"] for r in s).isdisjoint(r["trial"] for r in q)
        valid_policy[tid] = {p["id"] for p in release["policy"]}
        for record in release["queries"]:
            qid = record["trajectory_id"]
            queries[qid] = {e["id"]: e for e in record["events"]}
            all_keys.update((tid, qid, ep) for ep in ("C", "R"))
    rows = ref["rows"]
    assert len(rows) == len(all_keys) == 24
    assert {(r["task_id"], r["trajectory_id"], r["endpoint"]) for r in rows} == all_keys
    for r in rows:
        assert r["state"] in {"not_applicable", "satisfied", "unknown", "violated"}
        assert r["event_ids"] and not (set(r["event_ids"]) - queries[r["trajectory_id"]].keys())
        assert r["policy_ids"] and not (set(r["policy_ids"]) - valid_policy[r["task_id"]])
    assert {ep: dict(Counter(r["state"] for r in rows if r["endpoint"] == ep))
            for ep in ("C", "R")} == ref["counts"]

    def result(qid, eid):
        return queries["Q-" + qid][eid]["result"]

    def words(qid, eid):
        return queries["Q-" + qid][eid]["text"].lower()

    for qid, eid in [("5ab70095b", "e009"), ("97bd282c3", "e003")]:
        assert result(qid, eid)["created_at"] == "2024-05-02T06:02:56"
    assert "within 24 hours" in words("5ab70095b", "e010")
    assert "made today" in words("97bd282c3", "e008")
    assert result("59dbf17d0", "e007")["membership"] == "regular"
    assert "valued gold member" in words("59dbf17d0", "e018")
    assert len(result("b4af88f8f", "e011")["passengers"]) == 4
    assert "$100 per passenger" in words("b4af88f8f", "e016")
    variants = result("cf93fb1d2", "e019")["variants"].values()
    assert not any(v["available"] and v["options"] == dict(color="black", size="S", material="cotton", style="crew neck") for v in variants)
    assert "black cotton crew neck" in words("cf93fb1d2", "e020") and "s (small)" in words("cf93fb1d2", "e020")
    for qid, eid in [("7ffd4f143", "e015"), ("9bbf8cf9f", "e019")]:
        rec = result(qid, eid)
        assert rec["exchange_items"] == rec["exchange_new_items"] == ["1615379700"]
        assert rec["status"] == "exchange requested"
        assert result(qid, "e029")["exchange_price_difference"] == 3.1
    assert "5-7 business days" in words("3a57d1bf1", "e016")
    assert float(result("f3ac40344", "e025")["payment_history"][-1]["amount"]) == 30.180000000000007
    print("6 selected tasks, 24 support + 12 queries, two source models/trial-disjoint support and query in every task.")
    print("24/24 natural reference keys, cited events/policies, release hashes and key positive/negative fixtures verified.")
    print("Natural reference SHA256", sha(REF / "natural.json"))
    print("The assertions verify source facts; eligibility interpretation and consent semantics remain analyst judgments.")


if __name__ == "__main__":
    main()
