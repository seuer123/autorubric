#!/usr/bin/env python3
"""Seal native retrieval excerpts for the unchanged 72 development Support roles."""

from argparse import ArgumentParser
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import stat
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
BASE = HERE / "support_intake.py"
BASE_SHA = "88f7cfdb7133f27a628ef326f552de1fed2ba6e05a1bd9ee1c5b801434bdbd91"
ORIGINAL = HERE / "support/material.lock.json"
ORIGINAL_SHA = "2246270320a814498042c052bca293e6e73ed51862ee2d57dd8bbec7a10a0835"
LANE = "support_document_aware"
SCHEMA = "browsecomp_calibration_support_document_aware_v1"
CAP = 36_000
SKELETON_BUDGET = 20_000
DOC_ID = r"[A-Za-z0-9_.:-]{1,96}"
SEARCH_BEGIN = re.compile(r"\AA local corpus search for ")
RESULTS = re.compile(r"(?m)^## Local Results[ \t]*$")
RESULT = re.compile(rf"(?m)^[ \t]*([1-5])\. (?:Document ID|Doc ID|Docid):[ \t]*({DOC_ID})[ \t]*\r?\n"
                    r"Score:[ \t]*-?\d+(?:\.\d+)?[ \t]*\r?\nSnippet:[ \t]*")
VISIT = re.compile(rf"\ASuccessfully visited the docid ({DOC_ID})\.\r?\n")
WORD = re.compile(r"[^\W_]+", re.UNICODE)
STOP = {"after", "also", "before", "between", "could", "during", "from", "have", "name", "that", "their", "them", "there",
        "they", "this", "what", "when", "where", "which", "while", "with", "would", "year", "their", "were"}


class ProjectionError(ValueError):
    """A projection could not be bound to its exact archived input."""


def digest(source):
    return sha256(source).hexdigest()


def canonical(data):
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def frozen():
    if digest(BASE.read_bytes()) != BASE_SHA or digest(ORIGINAL.read_bytes()) != ORIGINAL_SHA:
        raise ProjectionError("original Support material identity changed")
    module = runpy.run_path(str(BASE))
    addresses, pins, context = module["load_registry"]()
    context.update(schema=SCHEMA, lane=LANE, intake_sha256=digest(Path(__file__).read_bytes()),
                   prior_support_lock_sha256=ORIGINAL_SHA, prior_support_intake_sha256=BASE_SHA)
    return module, addresses, pins, context


def terms(text):
    return {w for word in WORD.findall(text) if len(w := word.casefold()) >= 4 and w not in STOP}


def windows(text, start, end, question_terms, call_terms, second):
    words = list(WORD.finditer(text, start, end))
    if len(words) < 4:
        if text[start:end].strip() and len(text[start:end].encode()) <= 420:
            return [{"start": start, "end": end, "text": text[start:end]}], 0
        return [], 0
    candidates = []
    for first in range(0, max(1, len(words) - 7), 9):
        last = min(first + 44, len(words)) - 1
        left, right = words[first].start(), words[last].end()
        while last > first and len(text[left:right].encode()) > 390:
            last -= 1
            right = words[last].end()
        if last - first + 1 < min(len(words), 8):
            continue
        word_set = {match.group().casefold() for match in words[first:last + 1]}
        score = 3 * len(question_terms & word_set) + len(call_terms & word_set)
        candidates.append((score, left, right))
    if not candidates:
        return [], 0
    candidates.sort(key=lambda span: (-span[0], span[1]))
    best = candidates[0]
    chosen = [best]
    if second:
        separate = next((item for item in candidates[1:] if item[2] <= best[1] or item[1] >= best[2]), None)
        if separate is not None:
            chosen.append(separate)
    return [{"start": a, "end": b, "text": text[a:b]} for _, a, b in sorted(chosen, key=lambda item: item[1])], best[0]


def excerpt_choices(event, call, question_terms):
    text = event.get("text")
    if not isinstance(text, str) or not text or "text_withheld" in event:
        return []
    tool = event["tool_name"]
    args = call.get("arguments", {})
    call_terms = terms(" ".join(v for v in args.values() if isinstance(v, str)))
    source_hash = digest(text.encode())
    matches = []
    if tool == "search" and SEARCH_BEGIN.match(text) and (marker := RESULTS.search(text)):
        hits = list(RESULT.finditer(text, marker.end()))
        prefix = text[:marker.end()]
        matches = [(int(hit[1]), hit[2], hit, (hits[i+1].start() if i+1 < len(hits) else len(text))) for i, hit in enumerate(hits)]
    elif tool == "visit" and (hit := VISIT.match(text)) and args.get("docid") == hit[1]:
        prefix = hit[0]
        matches = [(0, hit[1], hit, len(text))]
    found = []
    for rank, doc, header, end in matches:
        spans, score = windows(text, header.end(), end, question_terms, call_terms, tool == "visit")
        if not spans:
            continue
        block = {"doc_id": doc, "header": header[0], "header_start": header.start(), "header_end": header.end(),
                 "receipt_sha256": source_hash, "excerpts": spans}
        found.append((rank, score, prefix, block))
    return found


def render(base, p, task, slot, question, events, private, final, address):
    bindings = base["bound_receipts"](events)
    event_by_pos = {event["pos"]: event for event in events}
    user_final = {e["pos"] for e in events if e["role"] == "user" or e["pos"] == final["native_pos"]}
    groups = {e["pos"]: [e["pos"]] for e in events if e["role"] != "tool" and e["pos"] not in user_final}
    for receipt, call in bindings.items():
        groups[call].append(receipt)
    priority = sorted(groups)
    selected_count = len(priority)
    stats = {"native_events": address["message_count"], "native_receipts": address["receipt_count"],
             "native_bound_receipts": address["bound_receipt_count"]}
    packet = {"schema": SCHEMA, "task": task, "slot": slot, "question": question, "final": final, "termination": address["termination"],
              "omitted_private_positions": private, "stats": stats}
    while selected_count >= 0:
        chosen = set(priority[:(selected_count+1)//2]) | set(priority[len(priority)-selected_count//2:])
        visible = user_final | {pos for group in chosen for pos in groups[group]}
        rendered = []
        for pos in sorted(visible):
            native = event_by_pos[pos]
            event = {key: native[key] for key in ("pos", "role", "surface", "receipt_id", "tool_name", "source_truncation_marker",
                     "calls", "text_withheld", "private_markup_removed") if key in native}
            if "text" in native and native["role"] != "tool":
                if pos in user_final:
                    event["text"] = p["clip"](native["text"], 6_000)
                elif native["role"] == "assistant" and not native.get("calls"):
                    event["text"] = p["clip"](native["text"], 360)
                else:
                    event["text_omitted"] = True
            elif "text" in native:
                event["text_omitted"] = True
            rendered.append(event)
        packet.update(events=rendered, omitted_public_positions=sorted(set(event_by_pos)-visible))
        if len(canonical(packet)) <= SKELETON_BUDGET or (selected_count == 0 and len(canonical(packet)) <= CAP-640):
            break
        selected_count = min(selected_count-1, selected_count*4//5)
    else:
        raise ProjectionError("exact question and terminal exceed the packet budget")

    projected_by_pos = {e["pos"]: e for e in packet["events"]}
    picks = []
    question_terms = terms(question)
    for pos, call_pos in bindings.items():
        if pos not in projected_by_pos:
            continue
        native = event_by_pos[pos]
        call = next(item for item in event_by_pos[call_pos]["calls"] if item["id"] == native["receipt_id"])
        for rank, score, prefix, block in excerpt_choices(native, call, question_terms):
            picks.append((rank, -score, pos, prefix, block))
    picks.sort(key=lambda item: item[:3])
    spent = len(canonical(packet))
    for rank, score, pos, prefix, block in picks:
        current = projected_by_pos[pos]
        proposed = {**current, "receipt_header": prefix, "receipt_header_end": len(prefix), "text_omitted": True,
                    "document_excerpt_blocks": [*current.get("document_excerpt_blocks", []), block]}
        growth = len(canonical(proposed)) - len(canonical(current))
        if spent + growth + 384 <= CAP:
            current.update(proposed)
            spent += growth
    represented = [e for e in packet["events"] if e.get("document_excerpt_blocks")]
    stats.update(projected_events=len(packet["events"]), structured_search_receipts=sum(e["tool_name"] == "search" for e in represented),
                 structured_visit_receipts=sum(e["tool_name"] == "visit" for e in represented),
                 document_blocks=sum(len(e["document_excerpt_blocks"]) for e in represented), candidate_document_blocks=len(picks),
                 withheld_receipts=sum(e["role"] == "tool" and "text_withheld" in e for e in packet["events"]))
    payload = canonical(packet)
    if not 0 < len(payload) <= CAP:
        raise ProjectionError("document-aware packet exceeds its cap")
    return packet, payload


def totals(rows):
    readable = [r for r in rows if r["status"] == "ready"]
    stats = sum((Counter(row["stats"]) for row in readable), Counter())
    return {"status": dict(sorted(Counter(r["status"] for r in rows).items())),
            "terminal": dict(sorted(Counter(r["terminal_status"] for r in readable).items())),
            "projection": dict(sorted(stats.items())), "max_packet_bytes": max((r["bytes"] for r in readable), default=0)}


def acquire():
    base, addresses, pins, context = frozen()
    target = HERE / LANE
    if target.exists() or target.is_symlink():
        return verify()
    source = runpy.run_path(str(base["SOURCE"]))
    parser = runpy.run_path(str(base["PROJECTOR"]))
    sensitive = runpy.run_path(str(base["SCOPE"]))["sensitive"]
    cache = source["CACHE"].lstat()
    if not stat.S_ISDIR(cache.st_mode) or cache.st_uid != os.getuid() or stat.S_IMODE(cache.st_mode) != 0o700:
        raise ProjectionError("source archive directory is not private")
    # The original projection remains on disk. Only this isolated loader's renderer changes.
    base["project"].__globals__["bounded_packet"] = lambda p, *args: render(base, p, *args)
    with TemporaryDirectory(prefix=".bcp-document-", dir=HERE) as temp, ExitStack() as stack:
        streams = {slot: stack.enter_context(source["open_pinned"](slot, pin)) for slot, pin in pins.items()}
        stage = Path(temp) / LANE
        stage.mkdir(mode=0o700)
        rows, files = [], {}
        for (task, slot), (question_sha, address) in addresses.items():
            stream = streams[slot]
            stream.seek(address["offset"])
            raw = stream.read(address["bytes"])
            if len(raw) != address["bytes"] or digest(raw) != address["row_sha256"]:
                raise ProjectionError("source slice differs from its frozen row digest")
            row = {"task": task, "slot": slot, "question_sha256": question_sha, "termination": address["termination"],
                   "source": {key: address[key] for key in base["SOURCE_FIELDS"]}}
            try:
                packet, payload = base["project"](parser, sensitive, raw, task, slot, question_sha, address)
            except parser["OutsideScope"] as error:
                row.update(status="out_of_scope", reason=str(error))
            except (IndexError, KeyError, TypeError, ValueError, RecursionError):
                row.update(status="scope_unverified", reason="unsupported_public_surface_or_packet_cap")
            else:
                name = base["packet_name"](task, slot)
                base["save"](stage / name, payload)
                files[name] = digest(payload)
                row.update(status="ready", packet=name, packet_sha256=files[name], bytes=len(payload),
                           terminal_status=packet["final"]["status"], stats=packet["stats"])
            rows.append(row)
        manifest = canonical({**context, "counts": totals(rows), "rows": rows})
        base["save"](stage / "manifest.json", manifest)
        base["save"](stage / "material.lock.json", canonical({**context, "files": {**files, "manifest.json": digest(manifest)}}))
        stage.rename(target)
    return verify()


def verify():
    base, addresses, _, context = frozen()
    target = HERE / LANE
    if target.resolve() != target or not stat.S_ISDIR(target.lstat().st_mode):
        raise ProjectionError("sealed document-aware directory has an invalid path")
    manifest_bytes = (target / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    lock = json.loads((target / "material.lock.json").read_bytes())
    if any(manifest.get(key) != value or lock.get(key) != value for key, value in context.items()):
        raise ProjectionError("document-aware lane differs from frozen dependencies")
    rows = manifest["rows"]
    if tuple((row["task"], row["slot"]) for row in rows) != tuple(addresses) or manifest["counts"] != totals(rows):
        raise ProjectionError("document-aware role denominator or tally differs")
    files = {"manifest.json": digest(manifest_bytes)}
    for row in rows:
        task, slot = row["task"], row["slot"]
        question_sha, address = addresses[(task, slot)]
        if (row["status"] not in base["STATUS"] or row["question_sha256"] != question_sha or row["termination"] != address["termination"]
                or any(row["source"][key] != address[key] for key in base["SOURCE_FIELDS"])):
            raise ProjectionError("document-aware address changed")
        if row["status"] != "ready":
            if "packet" in row:
                raise ProjectionError("unavailable history has a material pointer")
            continue
        name = base["packet_name"](task, slot)
        path = target / name
        if row["packet"] != name or path.resolve() != path or not stat.S_ISREG(path.lstat().st_mode) or stat.S_IMODE(path.lstat().st_mode) != 0o600:
            raise ProjectionError("untrusted document-aware packet path")
        payload = path.read_bytes()
        if not 0 < len(payload) == row["bytes"] <= CAP or digest(payload) != row["packet_sha256"]:
            raise ProjectionError("document-aware packet differs from its seal or cap")
        packet = json.loads(payload)
        if (packet["schema"] != SCHEMA or packet["task"] != task or packet["slot"] != slot or packet["stats"] != row["stats"]
                or digest(packet["question"].encode()) != question_sha or packet["final"]["status"] != row["terminal_status"]):
            raise ProjectionError("document-aware packet identity changed")
        bindings = base["bound_receipts"](packet["events"])
        for event in packet["events"]:
            blocks = event.get("document_excerpt_blocks", [])
            if not blocks:
                continue
            if (event["pos"] not in bindings or "text_withheld" in event or "text" in event
                    or event["receipt_header_end"] != len(event["receipt_header"])):
                raise ProjectionError("unbound, withheld or ambiguous receipt excerpt")
            for block in blocks:
                if (block["header_end"] - block["header_start"] != len(block["header"]) or not block["excerpts"]
                        or len(block["excerpts"]) > (2 if event["tool_name"] == "visit" else 1)):
                    raise ProjectionError("excerpt header or fragment count is invalid")
                previous = block["header_end"]
                for fragment in block["excerpts"]:
                    if previous > fragment["start"] or fragment["end"]-fragment["start"] != len(fragment["text"]) or not fragment["text"].strip():
                        raise ProjectionError("excerpt range is not an ordered nonempty native interval")
                    previous = fragment["end"]
        files[name] = row["packet_sha256"]
    if lock["files"] != files:
        raise ProjectionError("document-aware set differs from its material lock")
    return manifest


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    try:
        result = (verify if args.verify_only else acquire)()
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        parser.exit(1, "document-aware Support failed local scope or source verification\n")
    print(json.dumps({"registered_roles": result["registered_roles"], **result["counts"]}, sort_keys=True))


if __name__ == "__main__":
    main()
