"""Compare two sealed Support projections using the same frozen selector."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from select_pairs import LOCAL_RESULTS, SEARCH_BEGIN, SEARCH_BLOCK, SLOTS, VISIT_BEGIN, select_pairs


HERE = Path(__file__).resolve().parent
LEGACY_LOCK_SHA256 = "2246270320a814498042c052bca293e6e73ed51862ee2d57dd8bbec7a10a0835"
SELECTOR_SHA256 = "86b4b24bbd69018bdbd3d21d887df7fa10f20b89631d6e61d98dc7041e06841e"
TASKS = tuple(f"bcp_cal{index:03d}" for index in range(1, 25))
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
PACKET_CAP = 36_000


def _digest(data):
    return sha256(data).hexdigest()


def _read_verified(path, expected_sha256):
    if not isinstance(expected_sha256, str) or not SHA256_PATTERN.fullmatch(expected_sha256):
        raise ValueError("A sealed SHA-256 digest is required")
    if path.is_symlink() or not path.is_file():
        raise ValueError("The material file must be a local regular file")
    payload = path.read_bytes()
    if _digest(payload) != expected_sha256:
        raise ValueError(f"Material digest mismatch in {path.name}")
    return payload


def _load_material(directory, lock_sha256, lane):
    lock = json.loads(_read_verified(directory / "material.lock.json", lock_sha256))
    files = lock["files"]
    manifest = json.loads(_read_verified(directory / "manifest.json", files["manifest.json"]))
    if (
        lock.get("lane") != lane
        or lock.get("packet_cap_bytes") != PACKET_CAP
        or any(manifest.get(key) != value for key, value in lock.items() if key != "files")
    ):
        raise ValueError("Expected a sealed 36 KB Support material lane")
    roster = [(task, slot) for task in TASKS for slot in SLOTS]
    rows = manifest["rows"]
    if [(row["task"], row["slot"]) for row in rows] != roster:
        raise ValueError("Projection does not have the same registered task and Support roster")
    if set(files) != {"manifest.json"} | {f"packets/{task}/{slot}.json" for task, slot in roster}:
        raise ValueError("The material lock must cover exactly the manifest and all 72 Support packets")

    sources = {}
    packets = {task: {} for task in TASKS}
    for row in rows:
        task, slot = row["task"], row["slot"]
        name = f"packets/{task}/{slot}.json"
        if row["status"] != "ready" or row["packet"] != name or row["packet_sha256"] != files[name]:
            raise ValueError(f"Invalid Support manifest row for {task}/{slot}")
        path = directory / name
        if path.resolve() != path:
            raise ValueError(f"Support packet path redirects for {task}/{slot}")
        payload = _read_verified(path, files[name])
        if not 0 < len(payload) == row["bytes"] <= PACKET_CAP:
            raise ValueError(f"Support packet size mismatch for {task}/{slot}")
        packet = json.loads(payload)
        if (
            packet["task"] != task
            or packet["slot"] != slot
            or _digest(packet["question"].encode("utf-8")) != row["question_sha256"]
        ):
            raise ValueError(f"Support packet identity mismatch for {task}/{slot}")
        sources[task, slot] = (row["question_sha256"], row["source"])
        packets[task][slot] = packet
    return lock, sources, packets


def _span(start, end, text, minimum):
    if (
        type(start) is not int or type(end) is not int or not isinstance(text, str)
        or start < minimum or end <= start or len(text) != end - start
    ):
        raise ValueError("A retained native fragment has invalid Unicode source offsets")
    return end


def _adapt_structured_receipts(packet):
    # This is an input-format adapter. Each excerpt gets its own document boundary.
    # A selector window never spans a skipped native range.
    events = packet["events"]
    calls = {}
    receipts = Counter()
    for event in events:
        for call in event.get("calls", ()):
            if event["surface"] == "archived_assistant_with_calls" and call.get("id"):
                calls.setdefault(call["id"], []).append((event["pos"], call))
        if event["surface"] == "archived_tool_receipt" and event.get("receipt_id"):
            receipts[event["receipt_id"]] += 1
    projected = []
    block_count = 0
    excerpt_count = 0
    for event in events:
        blocks = event.get("document_excerpt_blocks")
        if blocks is None:
            projected.append(event)
            continue
        tool = event.get("tool_name")
        receipt = event.get("receipt_id")
        linked = calls.get(receipt, ())
        if (
            not isinstance(blocks, list) or not blocks
            or event["surface"] != "archived_tool_receipt" or event.get("text_withheld")
            or tool not in {"visit", "search"} or len(linked) != 1 or receipts[receipt] != 1
            or linked[0][0] >= event["pos"] or linked[0][1]["name"] != tool
        ):
            raise ValueError("Structured evidence must be an exact prior-call-bound public receipt")
        native_hashes = {block["receipt_sha256"] for block in blocks}
        if len(native_hashes) != 1 or not SHA256_PATTERN.fullmatch(next(iter(native_hashes))):
            raise ValueError("Structured evidence does not identify one native receipt")
        native_sha256 = next(iter(native_hashes))
        original = event.get("text")
        if isinstance(original, str) and _digest(original.encode("utf-8")) != native_sha256:
            raise ValueError("Complete receipt does not match the structured evidence digest")

        prelude = event["receipt_header"] if tool == "search" else ""
        end = len(prelude)
        if tool == "search":
            marker = LOCAL_RESULTS.search(prelude)
            if (
                event.get("receipt_header_end") != end
                or not SEARCH_BEGIN.match(prelude)
                or not marker
                or prelude[marker.end():].strip()
            ):
                raise ValueError("Unrecognized native search receipt prelude")
            if isinstance(original, str) and not original.startswith(prelude):
                raise ValueError("Structured search prelude does not match the complete receipt")
        elif len(blocks) != 1:
            raise ValueError("A bound visit must identify one native document")

        search_parts = []
        visit_parts = []
        previous_rank = 0
        for block in blocks:
            doc = block["doc_id"]
            header = block["header"]
            start = block["header_start"]
            end = _span(start, block["header_end"], header, end)
            if isinstance(original, str) and original[start:end] != header:
                raise ValueError("Structured document header does not match its native offsets")
            if tool == "search":
                match = SEARCH_BLOCK.fullmatch(header)
                if not match or match[1] != doc:
                    raise ValueError("Structured search header does not identify the declared document")
                rank = int(header.lstrip().split(".", 1)[0])
                if rank <= previous_rank:
                    raise ValueError("Native search result headers must be in rank order")
                previous_rank = rank
            else:
                match = VISIT_BEGIN.match(header)
                doc_argument = linked[0][1].get("arguments", {}).get("docid")
                if not match or header[match.end():].strip() or match[1] != doc or doc_argument != doc or start != 0:
                    raise ValueError("Structured visit header does not match the exact called document")

            excerpts = block["excerpts"]
            if not isinstance(excerpts, list) or not excerpts or (tool == "visit" and len(excerpts) > 2):
                raise ValueError("Unsupported number of exact native excerpts on a result")
            for excerpt in excerpts:
                start = excerpt["start"]
                text = excerpt["text"]
                end = _span(start, excerpt["end"], text, end)
                if isinstance(original, str) and original[start:end] != text:
                    raise ValueError("Structured document excerpt does not match its native offsets")
                if tool == "search":
                    if SEARCH_BLOCK.search(text):
                        raise ValueError("Structured excerpt crosses a native result boundary")
                    search_parts.append(header + text)
                else:
                    visit_parts.append(text)
            block_count += 1
            excerpt_count += len(excerpts)

        if tool == "search":
            text = "\n\n".join((prelude, *search_parts))
        else:
            text = {"head": header + visit_parts[0], "tail": visit_parts[1] if len(visit_parts) == 2 else ""}
        projected.append({**event, "text": text})
    return {**packet, "events": projected}, block_count, excerpt_count


def _run(packets):
    selections = {}
    counts = Counter()
    alternatives = 0
    strongest = None
    for task, tracks in packets.items():
        adapted = {}
        for slot, packet in tracks.items():
            adapted[slot], blocks, excerpts = _adapt_structured_receipts(packet)
            counts["structured_document_blocks"] += blocks
            counts["structured_document_excerpts"] += excerpts
        result = select_pairs(tracks["S1"]["question"], adapted, task)
        selections[task] = result
        coverage_key = "+".join(result["coverage"])
        candidate_key = "+".join(result["candidate"])
        counts["registered_tasks"] += 1
        counts["condition_indexes"] += result["condition_count"]
        counts["tasks_with_condition_hits"] += any(stat["condition_indexes"] for stat in result["features"].values())
        counts["candidate_switches"] += candidate_key != coverage_key
        counts["random_switches"] += result["random"] != result["coverage"]
        gains_in_task = 0
        for key, scores in result["pair_scores"].items():
            contrast = scores["contrast"]
            added = contrast["added_conditions"]
            if key == coverage_key:
                continue
            alternatives += bool(added)
            gains_in_task += bool(added)
            rank = (
                key == candidate_key, len(added), -len(contrast["lost_conditions"]),
                -len(contrast["lost_visited_conditions"]), contrast["document_delta"],
                contrast["visited_document_delta"],
            )
            if strongest is None or rank > strongest[0]:
                strongest = rank, {
                    "task": task,
                    "baseline": result["coverage"],
                    "alternative": key.split("+"),
                    "selected": key == candidate_key,
                    "contrast": contrast,
                    "review_routes": result["candidate_claims"] if key == candidate_key else [],
                }
        counts["tasks_with_alternative_additions"] += bool(gains_in_task)
        for arm, key in (("coverage", coverage_key), ("candidate", candidate_key)):
            counts[f"{arm}_document_total"] += result["pair_scores"][key]["substantive_documents"]
            counts[f"{arm}_visited_document_total"] += result["pair_scores"][key]["visited_documents"]
            counts[f"{arm}_condition_total"] += len(result["pair_scores"][key]["conditions"])
        for feature in result["features"].values():
            counts["registered_tracks"] += 1
            counts["tracks_with_substantive_docs"] += bool(feature["document_hashes"])
            counts["tracks_with_condition_hits"] += bool(feature["condition_indexes"])
            counts["bound_receipts"] += feature["bound_receipts"]
            counts["substantive_receipts"] += feature["substantive_receipts"]
            counts["per_track_document_total"] += len(feature["document_hashes"])
            counts["per_track_condition_total"] += len(feature["condition_indexes"])
    return selections, {
        **counts, "alternatives_with_added_conditions": alternatives,
        "strongest_nonbaseline_alternative": strongest[1] if strongest else None,
    }


def compare(modified_directory, modified_lock_sha256):
    _read_verified(HERE / "select_pairs.py", SELECTOR_SHA256)
    legacy_lock, legacy_sources, legacy_packets = _load_material(HERE / "support", LEGACY_LOCK_SHA256, "support")
    modified_lock, modified_sources, modified_packets = _load_material(
        modified_directory, modified_lock_sha256, "support_document_aware",
    )
    if (
        legacy_sources != modified_sources
        or legacy_lock["revision"] != modified_lock["revision"]
        or legacy_lock["archives"] != modified_lock["archives"]
    ):
        raise ValueError("The Support projections must use identical archived runs and exact delivered questions")
    old, old_summary = _run(legacy_packets)
    new, new_summary = _run(modified_packets)
    if old_summary["candidate_switches"] != 0:
        raise ValueError("The legacy projection did not reproduce its registered zero-switch result")
    rows = []
    for task in TASKS:
        before, after = old[task], new[task]
        row = {"task": task}
        for name, run in (("legacy", before), ("document_aware", after)):
            row[name] = {
                "random": run["random"], "coverage": run["coverage"], "candidate": run["candidate"],
                "pair_scores": run["pair_scores"],
            }
        rows.append(row)
    return {
        "selector_sha256": SELECTOR_SHA256,
        "legacy_lock_sha256": LEGACY_LOCK_SHA256,
        "document_aware_lock_sha256": modified_lock_sha256,
        "legacy": old_summary,
        "document_aware": new_summary,
        "coverage_pairs_changed_between_projections": sum(old[task]["coverage"] != new[task]["coverage"] for task in TASKS),
        "candidate_pairs_changed_between_projections": sum(old[task]["candidate"] != new[task]["candidate"] for task in TASKS),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document_aware_directory", type=Path)
    parser.add_argument("document_aware_lock_sha256")
    args = parser.parse_args()
    report = compare(args.document_aware_directory.resolve(), args.document_aware_lock_sha256)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
