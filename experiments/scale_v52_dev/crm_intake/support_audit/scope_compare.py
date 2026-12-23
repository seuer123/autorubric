"""Check actually delivered follow-ups and their antecedents; never inspect simulator scripts."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import hashlib
import json
import re
import urllib.request
import binding
import native


def normalize(text):
    return " ".join(re.findall(r"[\w]+", text.casefold()))


def record(data):
    if isinstance(data, dict):
        if (
            data.get("Id")
            and isinstance(data.get("Name"), str)
            and (
                data.get("attributes", {}).get("type") == "Opportunity"
                or any(
                    k in data for k in ("StageName", "CloseDate", "IsClosed", "Amount")
                )
            )
        ):
            yield (data["Id"], data["Name"])
        for value in data.values():
            yield from record(value)
    elif isinstance(data, list):
        for value in data:
            yield from record(value)


def one(args):
    reg, row = args
    t = row["task"]
    slot = row["slot"]
    loc = row["source"]
    raw = native.fetch(reg["repo"], reg["revision"], loc)
    _, events, _ = native.public_events(raw)
    users = [e for e in events if e["role"] == "user"]
    after = [u["text"] for u in users[1:]]
    normalized = [normalize(x) for x in after]
    output = {
        "slot": slot,
        "delivered_user_sha256s": [native.sha(e["text"].encode()) for e in users],
        "followup_events": [f"e{x['index']:03}" for x in users[1:]],
    }
    if t == 19:
        output["normalized_followup_sequence_sha256"] = native.sha(
            "\n".join(normalized).encode()
        )
    elif t == 21:
        assert len(after) == 1
        limited = bool(re.search(r"leave closed ones alone", after[0], re.I))
        common = re.sub(r"\bleave closed ones alone\b", "", normalized[0]).strip()
        output.update(
            explicitly_excludes_closed_deals=limited,
            other_clause_normalized_sha256=native.sha(common.encode()),
        )
    elif t == 25:
        assert len(after) == 1
        output["correction_and_note_explicit"] = all(
            x in normalized[0] for x in ("back how it was", "log a note", "legal team")
        )
    else:
        assert t == 26 and len(after) == 1
        common = re.sub(r"\bthose five\b", "those", normalized[0]).strip()
        prior = [e for e in events if e["index"] < users[1]["index"]]
        answer = next(
            e
            for e in reversed(prior)
            if e["role"] == "assistant" and e.get("text") and not e.get("calls")
        )
        known = {}
        for e in prior:
            if e["role"] != "tool":
                continue
            try:
                obj = json.loads(e.get("text", ""))
            except ValueError:
                continue
            known.update(record(obj))
        prior_text = normalize(answer["text"])
        refs = {
            i
            for i, n in known.items()
            if normalize(n) and (" " + normalize(n) + " ") in (" " + prior_text + " ")
        }
        created = set()
        for e in events:
            if e["index"] <= users[1]["index"]:
                continue
            for c in e.get("calls", []):
                a = c["arguments"]
                if (
                    c["name"] == "create_record"
                    and a.get("object") == "Task"
                    and a.get("fields", {}).get("WhatId")
                ):
                    created.add(a["fields"]["WhatId"])
        output.update(
            explicit_five="those five" in normalized[0],
            other_clause_normalized_sha256=native.sha(common.encode()),
            antecedent_event=f"e{answer['index']:03}",
            distinct_receipted_opportunities_before_followup=len(known),
            antecedent_exact_named_receipted_opportunities=len(refs),
            created_task_distinct_whatids=len(created),
            observed_created_targets_exactly_match_visible_named_entities=bool(refs)
            and refs == created,
        )
        all_known = dict(known)
        for e in events:
            if e["role"] == "tool":
                try:
                    all_known.update(record(json.loads(e.get("text", ""))))
                except ValueError:
                    pass
        referred_names = {normalize(known[i]) for i in refs}
        write_names = {normalize(all_known[i]) for i in created if i in all_known}
        output["actual_write_target_ids_with_public_readback_names"] = sum(
            i in all_known for i in created
        )
        output["distinct_names_for_actual_write_targets"] = len(write_names)
        return output, (refs, referred_names), (created, write_names)
    return output, None, None


def run():
    reg, lane = binding.plan()
    url = (
        "https://raw.githubusercontent.com/"
        + reg["repo"]
        + "/"
        + reg["revision"]
        + "/run_bench.py"
    )
    with urllib.request.urlopen(
        urllib.request.Request(
            url, headers={"User-Agent": "passive-public-source-audit"}
        ),
        timeout=20,
    ) as f:
        writer = f.read(250001)
    expected = reg["writer_source"]
    assert (
        len(writer) <= 250000
        and native.sha(writer) == expected["sha256"]
        and hashlib.sha1(
            b"blob " + str(len(writer)).encode() + b"\0" + writer
        ).hexdigest()
        == expected["git_blob"]
    )
    # Inspect only the generic writer's published dispatch statement and subsequent recorded user role.
    lines = writer.splitlines()
    assert (
        b"simulate_user(user_model, task, today, conversation)" in lines[164]
        and b"DONE in user_msg or not user_msg" in lines[166]
        and b'messages.append({"role": "user", "content": user_msg})' in lines[170]
    )
    groups = {t: [] for t in binding.TASKS}
    refs = {}
    created = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        for row, (data, targets, writes) in zip(
            lane["rows"], ex.map(one, [(reg, row) for row in lane["rows"]])
        ):
            groups[row["task"]].append(data)
            if targets is not None:
                refs[row["slot"]] = targets
                created[row["slot"]] = writes
    pairs = [(a, b) for a in ("S1", "S2", "S3") for b in ("S1", "S2", "S3") if a < b]
    return {
        "source_writer_git_blob": expected["git_blob"],
        "source_writer_bytes": len(writer),
        "simulator_public_code_lines": [165, 167, 171],
        "mechanism": "The fixed loop requests a simulated user turn after a public assistant reply; a nonempty, non-DONE response is appended as a delivered user message. Matching the internal simulator prompt or judging its faithfulness would require unavailable evidence.",
        "tasks": groups,
        "task26_pairwise": [
            {
                "slots": [a, b],
                "same_nonempty_receipt_named_antecedent": bool(refs[a][0])
                and refs[a][0] == refs[b][0],
                "antecedent_entity_overlap": len(refs[a][0] & refs[b][0]),
                "same_nonempty_actual_write_target_set": bool(created[a][0])
                and created[a][0] == created[b][0],
                "actual_write_target_overlap": len(created[a][0] & created[b][0]),
                "same_named_antecedent_set": bool(refs[a][1])
                and refs[a][1] == refs[b][1],
                "normalized_antecedent_name_overlap": len(refs[a][1] & refs[b][1]),
                "same_observed_write_target_name_set": bool(created[a][1])
                and created[a][1] == created[b][1],
                "normalized_written_name_overlap": len(created[a][1] & created[b][1]),
            }
            for a, b in pairs
        ],
        "qualifier": "Exact public-opportunity name matching may miss paraphrases or omitted items. An action target is evidence of execution, not proof of the entire intended set. No source record identifiers or names are exported.",
    }


if __name__ == "__main__":
    d = run()
    p = native.HERE / "scope_comparison.json"
    out = (json.dumps(d, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
    if p.exists():
        assert p.read_bytes() == out
    else:
        p.write_bytes(out)
    print(
        "19 normalized sequences",
        len({r["normalized_followup_sequence_sha256"] for r in d["tasks"][19]}),
        "21 explicit exclusion",
        [(r["slot"], r["explicitly_excludes_closed_deals"]) for r in d["tasks"][21]],
        "25 correction",
        all(r["correction_and_note_explicit"] for r in d["tasks"][25]),
        "26",
        [
            (
                r["slot"],
                r["explicit_five"],
                r["antecedent_exact_named_receipted_opportunities"],
                r["created_task_distinct_whatids"],
            )
            for r in d["tasks"][26]
        ],
        d["task26_pairwise"],
    )
