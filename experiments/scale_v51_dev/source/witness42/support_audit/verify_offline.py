"""Verify the released deidentified S-only evidence index without network access."""
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RELEASE = "25ab6c1f3c9fe9174b5b08b4a42ca4c5596b8b68a4d4b202546df975c2b53c8b"


def read(name):
    return json.loads((ROOT / name).read_bytes())


def sha(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def verify():
    assert sha("delivery.lock.json") == RELEASE
    assert all(
        sha(name) == expected
        for name, expected in read("delivery.lock.json")["files"].items()
    )
    scope = read("scope.json")
    report = read("result.json")
    assert (
        sha("../registration.lock.json")
        == report["registration_sha256"]
        == scope["parent_registration_sha256"]
    )
    assert report["task"] == scope["task"] == 42
    rows = report["rows"]
    assert len(rows) == 3 and {row["slot"] for row in rows} == {"S1", "S2", "S3"}
    assert (
        len({row["model"] for row in rows})
        == len({row["normalized_provider_group"] for row in rows})
        == 3
    )
    assert len({row["opening_user_sha256"] for row in rows}) == 1
    assert len({row["shared_suffix_sha256"] for row in rows}) == 1
    distinct = set()
    for row in rows:
        src = scope["roles"][row["slot"]]
        assert (src["blob"], src["bytes"]) == (
            row["source_git_blob"],
            row["archive_bytes"],
        )
        index = {v["event"]: v for v in row["events"]}
        assert len(index) == len(row["events"])
        assert all(
            r["event"] == f"e{r['source_message_index']:03}" for r in index.values()
        )
        users = [r for r in index.values() if r["actor"] == "user"]
        assert [r["event"] for r in users] == [row["user_instruction_source_event"]]
        calls = row["calls"]
        assert (
            len({c["event"] for c in calls})
            == len({c["receipt"] for c in calls})
            == row["paired_receipts"]
            == len(calls)
        )
        assert Counter(c["operation"] for c in calls) == Counter(row["operations"])
        actual_writes = []
        for c in calls:
            msg = index[c["event"].split(".")[0]]
            assert (
                msg["actor"] == "assistant"
                and msg["call_refs"][c["source_call_ordinal"] - 1] == c["event"]
            )
            receipt = index[c["receipt"]]
            assert receipt["actor"] == "tool" and receipt["responds_to"] == c["event"]
            assert msg["source_message_index"] < receipt["source_message_index"]
            if c["operation"] == "create_record":
                assert users[0]["source_message_index"] < msg["source_message_index"]
                actual_writes.append(receipt)
        assert (
            sum(
                v.get("success") is True and v.get("has_returned_object_id") is True
                for v in actual_writes
            )
            == row["writes_with_success_and_returned_id"]
        )
        assert len(actual_writes) == row["write_count"]
        distinct.add(tuple((c["operation"], c["object_type"]) for c in calls))
    assert len(distinct) == report["distinct_call_sequences"]
    return {
        "roles": len(rows),
        "paired": sum(r["paired_receipts"] for r in rows),
        "writes_with_success_and_id": sum(
            r["writes_with_success_and_returned_id"] for r in rows
        ),
        "distinct_sequences": len(distinct),
    }


if __name__ == "__main__":
    print(json.dumps(verify()))
