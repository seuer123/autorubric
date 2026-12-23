"""Offline material/dedup/source checks. No network, graders, or other role bodies."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import json
import sys
import build

HERE = Path(__file__).resolve().parent


def run():
    lane, _, assignment = build.registration()
    m = build.read(HERE / "manifest.json")
    lock = build.read(HERE / "delivery.lock.json")
    assert lock["registration_sha256"] == m["registration_sha256"] == build.PIN
    assert lock["public_view_sha256"] == m["public_view_sha256"] == build.VIEW_PIN
    for name, sha in lock["files"].items():
        path = (HERE / name).resolve()
        assert path.is_relative_to(HERE) and build.h(path.read_bytes()) == sha
    assert lock["source_dependency_sha256"] == {
        "previous_fetch": build.h(build.FETCH.read_bytes()),
        "span_scanner": build.h(build.SCANNER.read_bytes()),
    }
    assert m["support_assignment_sha256"] == assignment
    expected = {(r["task"], r["slot"]): r for r in lane["rows"]}
    actual = {(r["task"], r["slot"]): r for r in m["rows"]}
    assert len(actual) == len(m["rows"]) == 72 and set(expected) == set(actual)
    counters = Counter()
    for key, row in actual.items():
        src = expected[key]["source"]
        assert (
            src["blob"] == row["source_git_blob"]
            and src["model"] == row["source_model"]
            and src["bytes"] == row["expected_source_bytes"]
        )
        if row["status"] != "ready":
            assert row.get("failure")
            continue
        rp = HERE / row["packet"]
        assert (
            rp.is_relative_to(HERE)
            and rp.stat().st_size == row["compact_bytes"]
            and build.h(rp.read_bytes()) == row["packet_sha256"]
        )
        packet = build.read(rp)
        build.validate_packet(packet, row)
        view = packet["view"]["events"]
        assert len(view) == row["event_count"] and len(
            row["delivered_user_sha256s"]
        ) == sum(e[1] == "user" for e in view)
        assert (
            row["opening_user_sha256"] == row["delivered_user_sha256s"][0]
            and row["source_bytes"] == row["expected_source_bytes"]
        )
        assert row["calls"] == sum(
            len(b["calls"])
            for _, r, b in view
            if r == "assistant" and isinstance(b, dict)
        )
        assert row["paired_receipts"] == sum(
            b["call_id"] is not None for _, r, b in view if r == "tool"
        )
        counters.update(
            {
                "ready": 1,
                "source_bytes": row["source_bytes"],
                "projection_bytes": row["compact_bytes"],
                "events": row["event_count"],
                "calls": row["calls"],
                "paired_receipts": row["paired_receipts"],
                "known_clock": row["runtime_date"] is not None,
                "matched_final": row["final_reply_matches_last_delivered_assistant"],
            }
        )
    assert (
        counters["ready"] == m["ready"]
        and counters["source_bytes"] == m["source_bytes_unique"]
        and counters["projection_bytes"] == m["projected_bytes"]
    )
    assert len(m["tasks"]) == 18
    counters["different_objective_groups"] = sum(
        t["projected_openings"] != 1 for t in m["tasks"]
    )
    return dict(counters)


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
