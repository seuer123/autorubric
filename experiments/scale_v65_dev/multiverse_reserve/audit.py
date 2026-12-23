"""Build a reserve from frozen MultiVerse metadata, without reading task or execution bodies."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import importlib.util
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V59 = EXP / "scale_v59_dev" / "multiverse_intake"
METADATA = V59 / "metadata_audit.json"
PREVIOUS = (
    EXP / "scale_v60_dev" / "multiverse_admission" / "registration.json",
    EXP / "scale_v62_dev" / "multiverse_holdout" / "registration.json",
)
NEW_SERVICE_TIERS = (
    ("crm_core", {"hubscape"}),
    ("professional_networking_reserve", {"hubscape", "linkedup"}),
    ("expense_reserve", {"hubscape", "linkedup", "sapspend"}),
)
SETTINGS = ("ST", "IF", "MT", "MTIF")
DIRECT_EXCLUSION = {"device_actions", "device_setting", "githut", "githut_actions", "messages", "phone", "strope", "whatsup"}


def digest(data):
    return sha256(data).hexdigest()


def frozen(path):
    raw = path.read_bytes()
    return json.loads(raw), digest(raw)


def counts(rows):
    categories = Counter(row["setting"] for row in rows)
    return {setting: categories[setting] for setting in SETTINGS}


def summary(rows, commerce):
    store_rows = [row for row in rows if set(row["service_names"]) & commerce]
    conditions = {"IF", "MTIF"}
    return {
        "total": len(rows), "setting_counts": counts(rows),
        "scenario_type_counts": dict(sorted(Counter(row["scenario_type"] for row in rows).items())),
        "with_store_or_help": len(store_rows), "store_or_help_setting_counts": counts(store_rows),
        "if_or_mtif": sum(row["setting"] in conditions for row in rows),
    }


def roster():
    source, metadata_sha = frozen(METADATA)
    previous = [frozen(path) for path in PREVIOUS]
    used = [{row["task_key_sha256"] for row in publication["rows"]} for publication, _ in previous]
    assert [len(ids) for ids in used] == [11, 22] and not used[0] & used[1]
    occupied = used[0] | used[1]
    commerce = set(source["commerce_and_support_allowlist"])
    earlier_scope = set(source["extended_office_allowlist"]) | commerce
    records = [
        {**row, "service_names": sorted({name.lower() for name in row["service_names"]})}
        for row in source["metadata"] if row["task_key_sha256"] not in occupied
    ]
    records.sort(key=lambda row: row["task_key_sha256"])
    assert len(records) == 367 and len({row["task_key_sha256"] for row in records}) == 367
    broad = [row for row in records if set(row["service_names"]) & commerce]
    assert len(broad) == 76
    plausible_rows = []
    for row in records:
        extras = set(row["service_names"]) - earlier_scope
        assert extras, "All previously allowed rows should already be registered"
        for tier, allowed in NEW_SERVICE_TIERS:
            if extras <= allowed:
                assert not extras & DIRECT_EXCLUSION
                plausible_rows.append({
                    "task_key_sha256": row["task_key_sha256"], "setting": row["setting"],
                    "scenario_type": row["scenario_type"], "service_names": row["service_names"],
                    "additional_services": sorted(extras), "tier": tier,
                })
                break
    print_counts = {
        tier: summary([row for row in plausible_rows if row["tier"] == tier], commerce)
        for tier, _ in NEW_SERVICE_TIERS
    }
    assert [c["total"] for c in print_counts.values()] == [7, 10, 6]
    return {
        "release": source["release"], "website_commit": source["website_commit"],
        "parquet_data_commit": source["data_commit"], "upstream_code_commit": source["code_commit"],
        "allowed_input_columns": ["task_id", "setting", "scenario_type", "available_services"],
        "inputs": {str(path.relative_to(EXP)): sha for path, sha in zip(
            (METADATA, *PREVIOUS), (metadata_sha, *(sha for _, sha in previous)), strict=True)},
        "published_counts": {"task_ids": source["task_ids"], "execution_blobs": source["run_files"],
                             "models": len(source["model_developers"]),
                             "model_developers": len(set(source["model_developers"].values()))},
        "roster_status": "Unopened metadata inventory, sorted by hash. No role assignment or verified episode properties.",
        "excluded_previously_registered": [11, 22], "all_remaining": summary(records, commerce),
        "prior_service_allowlist": sorted(earlier_scope),
        "cumulative_new_service_allowlists": {tier: sorted(allow) for tier, allow in NEW_SERVICE_TIERS},
        "excluded_service_indicators": sorted(DIRECT_EXCLUSION),
        "tier_counts_disjoint": print_counts,
        "all_23_allowlisted_tiers": summary(plausible_rows, commerce),
        "store_or_help_broad_counts": summary(broad, commerce),
        "store_or_help_broad_with_direct_exclusion": sum(bool(set(row["service_names"]) & DIRECT_EXCLUSION) for row in broad),
        "store_or_help_broad_in_allowlisted_tiers": sum(bool(set(row["service_names"]) & commerce) for row in plausible_rows),
        "rows": plausible_rows,
    }


def schema():
    """Read only the schema footer of each Parquet, without loading any row group."""
    import pyarrow.parquet as parquet

    loader = importlib.util.spec_from_file_location("v59_metadata_audit", V59 / "audit.py")
    assert loader is not None and loader.loader is not None
    original = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(original)

    def one(setting):
        size = original.SETTINGS[setting]
        url = (f"https://huggingface.co/datasets/google/MultiVerse/resolve/{original.DATA}"
               f"/data/{setting}/validation-00000-of-00001.parquet?download=true")
        reader = original.MetadataRanges(url, size)
        trailer = reader.exact(size - 8, size)
        assert trailer[4:] == b"PAR1"
        start = size - 8 - int.from_bytes(trailer[:4], "little")
        content = reader.exact(start, size - 8)
        reader.allowed.append((start, size, content + trailer))
        meta = parquet.read_metadata(reader)
        assert meta.num_rows == 100
        return setting, {"columns": list(meta.schema.to_arrow_schema().names),
                         "transport_bytes": sum(high-low for low, high in reader.seen),
                         "ranges": reader.seen, "footer_sha256": digest(content + trailer)}

    with ThreadPoolExecutor(max_workers=len(SETTINGS)) as pool:
        by_setting = dict(pool.map(one, SETTINGS))
    columns = [report["columns"] for report in by_setting.values()]
    assert all(item == columns[0] for item in columns)
    possible_titles = [name for name in columns[0]
                       if name == "task_name" or any(word in name.lower() for word in ("title", "summary", "headline"))]
    return {"parquet_data_commit": original.DATA, "metadata": by_setting,
            "candidate_separately_stored_name_fields": possible_titles, "row_group_column_chunks_opened": 0}


def persist(name, obj, write):
    path = HERE / name
    if write and not path.exists():
        contents = json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        with path.open("x", encoding="utf-8") as stream:
            stream.write(contents)
    else:
        assert json.loads(path.read_text()) == json.loads(json.dumps(obj)), path


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write missing deterministic artifacts")
    parser.add_argument("--footer", action="store_true", help="recheck official Parquet footer schema only")
    args = parser.parse_args()
    result = roster()
    persist("roster.json", result, args.write)
    if args.footer:
        persist("footer_schema.json", schema(), args.write)
    print(json.dumps(result["tier_counts_disjoint"], sort_keys=True))


if __name__ == "__main__":
    main()
