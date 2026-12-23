"""Read-only check of probe inputs, exact quotes, and cited readback structure."""

from collections import Counter
import re

from requirements_probe import CASES, HOME, ROOT, SLOTS, check, digest, fields, output, read, selection, source


READ = re.compile(r"(?:^|_)(?:get|list|search|read|lookup|fetch|retrieve)(?:_|$)")
WRITE = re.compile(r"(?:^|_)(?:add|append|create|update|set|move|send|submit|edit|remove|delete)(?:_|$)")


def distinctive(value):
    return bool(re.search(r"[A-Za-z][_-]?\d|\d[A-Za-z]|@|!|/", value)) and len(value) >= 4


def link_structure(witness, index):
    citations = [index[c["address"]] for c in witness["citations"]]
    pairs = {}
    for action in citations:
        if not action["call_id"]:
            continue
        for result in citations:
            if result["role"] == "toolResult" and result["link"] == action["call_id"]:
                pairs[action["event"], result["event"]] = action, result
    return pairs


def auditable_readback(witness, index):
    """Double-check independent write/read, exact object marker and chronology."""
    pairs = link_structure(witness, index)
    target = witness["target"]
    for (write, wt), (a, response_a) in pairs.items():
        if not WRITE.search(a["tool"] or ""):
            continue
        for (read_pos, rt), (b, response_b) in pairs.items():
            if not (write < wt < read_pos < rt and READ.search(b["tool"] or "")):
                continue
            first = any(target in t for e in (a, response_a) for t in e["text"])
            second = any(target in t for e in (b, response_b) for t in e["text"])
            if first and second and distinctive(target):
                return True
    return False


def verify():
    for name, expected in read(HOME / "design.lock.json")["files"].items():
        assert digest(ROOT / name) == expected
    r = read(HOME / "results.json")
    catalogs = read(HOME / "catalog_plan.json")
    witnesses = read(HOME / "witness_plan.json")
    assert len(catalogs) == len(CASES) and len(witnesses) <= 4 * len(CASES)
    for job in catalogs + witnesses:
        packet = read(HOME / "gen_inputs" / f"{job['key']}.json")
        result = output(job)
        if result is None:
            continue
        p = HOME / "gen_outputs" / f"{job['key']}.json"
        assert check(read(p)["raw"], "gen", packet) == result
        expected = r["track_outputs"][job["task"]][job["slot"]] if "slot" in job else r["catalog"][job["task"]]
        assert result == expected
    stats = {}
    for task, results in r["track_outputs"].items():
        tracks, original = source(task)
        tally = Counter()
        for slot, response in results.items():
            if response is None:
                continue
            index = fields({slot: tracks[slot]}, False)
            for witness in response["witnesses"]:
                kind = witness["kind"]
                tally[kind] += 1
                if kind == "readback":
                    tally["target_linked_readback"] += auditable_readback(witness, index)
            tally["structurally_rejected"] += sum(response["rejected"].values())
        if set(results) == set(SLOTS) and all(results.values()):
            assert r["choices"][task] == selection(original, results)
        stats[task] = dict(tally)
    return stats


if __name__ == "__main__":
    print(verify())
