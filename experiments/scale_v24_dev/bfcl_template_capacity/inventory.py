"""Count metadata-eligible BFCL task templates without reading model results."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
REVISION = "6ea57973c7a6097fd7c5915698c54c17c5b1b6c8"
ROOT = f"https://raw.githubusercontent.com/ShishirPatil/gorilla/{REVISION}/berkeley-function-call-leaderboard/bfcl_eval/data"
CATEGORIES = ("multi_turn_base", "multi_turn_miss_func", "multi_turn_miss_param", "multi_turn_long_context")
CLASSES = {"TravelAPI", "TicketAPI"}
CAP = 8_000_000


def stable(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return sha256(value).hexdigest()


def commit(path, values):
    body = (json.dumps(values, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    if path.exists():
        assert body == path.read_bytes(), path
    else:
        path.write_bytes(body)


def fetch():
    source, entries = {}, []
    for category in CATEGORIES:
        url = f"{ROOT}/BFCL_v4_{category}.json"
        req = Request(url, headers={"User-Agent": "autorubric-static-metadata"})
        with urlopen(req, timeout=25) as f:
            content = f.read(CAP + 1)
        assert len(content) <= CAP, category
        rows = [json.loads(line) for line in content.splitlines() if line.strip()]
        assert len(rows) == len({r["id"] for r in rows})
        accepted = []
        for row in rows:
            types = set(row["involved_classes"])
            if not types or not types <= CLASSES:
                continue
            classes = sorted(types)
            paths = row.get("path", [])
            assert paths and all(name.partition(".")[0] in CLASSES for name in paths)
            configuration = row["initial_config"]
            accepted.append({"category": category, "id": row["id"], "classes": classes,
                             "turn_count": len(row["question"]), "tool_sequence": paths,
                             "question_config_sha256": digest(stable([row["question"], configuration])),
                             "initial_config_sha256": digest(stable(configuration))})
        source[category] = {"url": url, "bytes": len(content), "sha256": digest(content),
                            "rows": len(rows), "metadata_eligible": len(accepted)}
        entries.extend(accepted)
    return source, entries


def aggregate(source, entries):
    by_task = Counter(r["question_config_sha256"] for r in entries)
    routes = Counter(tuple(e["tool_sequence"]) for e in entries)
    return {"source_revision": REVISION, "source_files": source, "allowed_classes": sorted(CLASSES),
            "eligible_ids": len(entries), "distinct_question_and_initial_config": len(by_task),
            "repeat_question_config_ids": sum(v - 1 for v in by_task.values()),
            "distinct_tool_sequence_proxies": len(routes),
            "class_counts": dict(Counter("+".join(x["classes"]) for x in entries)),
            "scope": "Metadata capacity only. IDs have not been joined to archived model roles, complete receipts, source release state, references, or independent families.",
            "rows": entries}


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    path = HERE / "inventory.json"
    if args.fetch:
        source, rows = fetch()
        commit(path, aggregate(source, rows))
    else:
        values = json.loads(path.read_bytes())
        assert aggregate(values["source_files"], values["rows"]) == values
    verified = json.loads(path.read_bytes())
    print({k: v for k, v in verified.items() if k not in ("rows", "source_files")}, flush=True)
