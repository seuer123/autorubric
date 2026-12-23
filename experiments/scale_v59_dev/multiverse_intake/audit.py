"""Inventory the fixed MultiVerse v1.1.0 release without reading evaluation bodies."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
SITE = "979f2b1f1404648eabd50f2f5b92f8a3011acf7c"
SOURCE = "2dbed79133752118d58a3ee367f3fa9f0fbac3c8"
DATA = "506a01401963f1d5a7bcf025d41a406b64c5b9e0"
REPO = "multiverse-benchmark/multiverse-benchmark.github.io"
API = f"https://api.github.com/repos/{REPO}/git/trees/{SITE}?recursive=1"
RAW = f"https://raw.githubusercontent.com/{REPO}/{SITE}"
PREFIX = "public/data/v1.1.0"
SETTINGS = {"IF": 8484123, "MT": 16507698, "MTIF": 18159053, "ST": 11161751}
COLUMNS = ("task_id", "setting", "scenario_type", "available_services")
MODEL_DEVELOPERS = {
    "claude_fable_5_1": "Anthropic",
    "claude_opus_5_5": "Anthropic",
    "claude_sonnet_5_5": "Anthropic",
    "deepseek_v4_1_flash": "DeepSeek",
    "gemini_3_5_flash_thinking": "Google",
    "gemini_3_8_flash_thinking": "Google",
    "gemini_4_argon": "Google",
    "glm_5_3": "Z.ai",
    "gpt_5_6_sol": "OpenAI",
    "gpt_6_1_sol": "OpenAI",
    "gpt_6_astra": "OpenAI",
    "kimi_k3": "Moonshot",
}
OFFICE = frozenset({
    "docfluence", "generic_reminders", "gridwell_calendar", "gridwell_chat",
    "gridwell_docs", "gridwell_drive", "gridwell_mail", "gridwell_meet",
    "gridwell_sheets", "gridwell_slides", "notes_and_lists", "slick",
})
STORE = frozenset({"shopster", "zenhelp"})
OFFICE_EXTENDED = OFFICE | {"contacts", "clock", "salespower", "zira", "notifications"}
EXAMPLE_MODELS = (
    "claude_opus_5_5", "deepseek_v4_1_flash", "gemini_3_8_flash_thinking", "kimi_k3", "glm_5_3",
)


def wire(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def fetch_json(url):
    with urlopen(Request(url, headers={"Accept": "application/json"}), timeout=30) as response:
        body = response.read()
    return json.loads(body), sha256(body).hexdigest()


class MetadataRanges(io.RawIOBase):
    """Expose a virtual Parquet file backed by strict, small HTTP range requests."""

    def __init__(self, url, length):
        super().__init__()
        self.url = url
        self.length = length
        self.position = 0
        self.allowed = []
        self.seen = []

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        position = (0, self.position, self.length)[whence] + offset
        if position < 0:
            raise ValueError("Negative position")
        self.position = position
        return position

    def exact(self, start, stop):
        if not (0 <= start < stop <= self.length and stop - start <= 200000):
            raise ValueError("Unexpected metadata range length")
        h = {"Range": f"bytes={start}-{stop-1}", "Accept-Encoding": "identity"}
        with urlopen(Request(self.url, headers=h), timeout=35) as response:
            assert response.status == 206
            assert response.headers["Content-Range"] == f"bytes {start}-{stop-1}/{self.length}"
            payload = response.read(stop - start + 1)
        assert len(payload) == stop - start
        self.seen.append((start, stop))
        return payload

    def read(self, size=-1):
        start = self.position
        stop = self.length if size < 0 else min(self.length, start + size)
        self.position = stop
        # Arrow can read ahead for footer discovery. Return synthetic zeros in
        # any unrequested areas so no other column bytes cross the wire.
        payload = bytearray(max(0, stop-start))
        for lo, hi, content in self.allowed:
            if start < hi and lo < stop:
                head, end = max(start, lo), min(stop, hi)
                payload[head-start:end-start] = content[head-lo:end-lo]
        return bytes(payload)


def fetch_columns(setting, nbytes):
    import pyarrow.parquet as parquet

    url = (f"https://huggingface.co/datasets/google/MultiVerse/resolve/{DATA}"
           f"/data/{setting}/validation-00000-of-00001.parquet?download=true")
    reader = MetadataRanges(url, nbytes)
    last = reader.exact(nbytes-8, nbytes)
    assert last[4:] == b"PAR1"
    start = nbytes - 8 - int.from_bytes(last[:4], "little")
    reader.allowed.append((start, nbytes, reader.exact(start, nbytes-8) + last))
    meta = parquet.read_metadata(reader)
    for i in range(meta.num_row_groups):
        group = meta.row_group(i)
        for j in range(group.num_columns):
            col = group.column(j)
            if col.path_in_schema.split(".")[0] not in COLUMNS:
                continue
            low = min(x for x in (col.dictionary_page_offset, col.data_page_offset) if x is not None and x > 0)
            high = low + col.total_compressed_size
            assert high <= start
            reader.allowed.append((low, high, reader.exact(low, high)))
    table = parquet.ParquetFile(reader, metadata=meta, pre_buffer=False).read(columns=list(COLUMNS), use_threads=False)
    assert tuple(table.column_names) == COLUMNS and len(table) == 100
    return table.to_pylist(), {"requested_ranges": reader.seen, "transport_bytes": sum(hi-lo for lo, hi in reader.seen)}


def path_scope(services, office):
    names = frozenset(name.lower() for name in services)
    if names and names <= office:
        return "office_only"
    if names & STORE and names <= office | STORE:
        return "commerce_or_support_and_office"
    return "outside_conservative_allowlist"


def summaries(metadata):
    groups = {s: [row for row in metadata if row["setting"] == s] for s in SETTINGS}
    return {
        "scope_counts_by_setting": {
            s: dict(Counter(path_scope(row["service_names"], OFFICE) for row in rows))
            for s, rows in groups.items()
        },
        "extended_scope_counts_by_setting": {
            s: dict(Counter(path_scope(row["service_names"], OFFICE_EXTENDED) for row in rows))
            for s, rows in groups.items()
        },
        "any_advertised_commerce_or_support_by_setting": {
            s: sum(bool({n.lower() for n in row["service_names"]} & STORE) for row in rows)
            for s, rows in groups.items()
        },
        "scenario_types": dict(Counter(row["scenario_type"] for row in metadata)),
    }


def project_metadata(tree, manifest, data):
    assert not tree["truncated"] and manifest["taskCount"] == 400
    site_ids = {record["id"]: record["setting"] for record in manifest["tasks"]}
    assert Counter(site_ids.values()) == {s: 100 for s in SETTINGS}
    objects = {e["path"]: e for e in tree["tree"] if e["type"] == "blob"}
    model_paths = defaultdict(dict)
    for name, e in objects.items():
        if not name.startswith(PREFIX + "/runs/") or not name.endswith(".json.gz"):
            continue
        model, gz_file = name.removeprefix(PREFIX + "/runs/").split("/")
        task_id = gz_file[:-len(".json.gz")]
        model_paths[model][task_id] = (e["sha"], e["size"])
    assert set(model_paths) == set(MODEL_DEVELOPERS)
    assert all(set(items) == set(site_ids) for items in model_paths.values())
    assert all(len({model_paths[m][task_id][0] for m in model_paths}) == 12 for task_id in site_ids)
    assert len({MODEL_DEVELOPERS[m] for m in EXAMPLE_MODELS}) == len(EXAMPLE_MODELS) == 5
    metadata = []
    for r in data:
        task = r["task_id"]
        setting = r["setting"]
        assert site_ids[task] == setting
        names = r["available_services"]
        if isinstance(names, str):
            names = json.loads(names)
        names = sorted(set(names))
        metadata.append({"task_key_sha256": sha256(task.encode()).hexdigest(), "setting": setting,
                         "scope": path_scope(names, OFFICE), "service_names": names, "scenario_type": r["scenario_type"]})
    metadata.sort(key=lambda row: row["task_key_sha256"])
    assert len({row["task_key_sha256"] for row in metadata}) == 400
    filenames = {
        "task_definitions": "/tasks/{task}.json.gz",
        "authored_initial_state": "/states/{task}/initial.json.gz",
        "authored_reference_state": "/states/{task}/final.json.gz",
    }
    files_present = {key: sum(PREFIX + pattern.format(task=task) in objects for task in site_ids)
                     for key, pattern in filenames.items()}
    return {
        "release": "v1.1.0", "code_commit": SOURCE, "website_commit": SITE,
        "data_commit": DATA, "directory_url": API, "source_manifest": RAW + "/" + PREFIX + "/manifest.json",
        "task_ids": len(site_ids), "run_files": sum(len(files) for files in model_paths.values()),
        "model_runs": {model: len(value) for model, value in model_paths.items()},
        "model_developers": MODEL_DEVELOPERS,
        "task_path_sha256": sha256(wire(mapped_model_paths(model_paths, site_ids))).hexdigest(),
        "example_distinct_developer_models": EXAMPLE_MODELS,
        "settings_counts": dict(Counter(site_ids.values())),
        "snapshot_objects_found": files_present, "authored_state_coverage": manifest["states"],
        "office_allowlist": sorted(OFFICE), "extended_office_allowlist": sorted(OFFICE_EXTENDED),
        "commerce_and_support_allowlist": sorted(STORE), **summaries(metadata),
        "metadata": metadata,
        "eligible_status": "Files exist and keys align; no task provisionally admitted by endpoint, coverage gain, natural terminal state or validity.",
    }


def mapped_model_paths(model_paths, site_ids):
    return {sha256(task.encode()).hexdigest(): {model: model_paths[model][task] for model in MODEL_DEVELOPERS}
            for task in site_ids}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    dest = HERE / "metadata_audit.json"
    if args.fetch:
        from concurrent.futures import ThreadPoolExecutor
        from functools import partial

        with ThreadPoolExecutor(max_workers=3) as pool:
            report_jobs = [pool.submit(fetch_json, u) for u in (API, RAW + "/" + PREFIX + "/manifest.json")]
            cfg = partial(fetch_columns)
            data_jobs = {setting: pool.submit(cfg, setting, n) for setting, n in SETTINGS.items()}
            (tree, tree_sha), (manifest, manifest_sha) = [job.result() for job in report_jobs]
            downloaded = {key: job.result() for key, job in data_jobs.items()}
        rows = [r for records, receipt in downloaded.values() for r in records]
        output = project_metadata(tree, manifest, rows)
        output["scope_source_receipts"] = {
            "git_directory_sha256": tree_sha, "website_manifest_sha256": manifest_sha,
            "parquet_metadata_only": {s: receipt for s, (_, receipt) in downloaded.items()},
        }
        payload = wire(output)
        if dest.exists():
            assert dest.read_bytes() == payload
        else:
            with dest.open("xb") as stream:
                stream.write(payload)
    else:
        output = json.loads(dest.read_bytes())
    assert output["task_ids"] == 400 and output["run_files"] == 4800
    assert {row["scope"] for row in output["metadata"]} <= {"office_only", "commerce_or_support_and_office", "outside_conservative_allowlist"}
    assert all(row["scope"] == path_scope(row["service_names"], OFFICE) for row in output["metadata"])
    assert all(output[key] == value for key, value in summaries(output["metadata"]).items())
    assert sum(sum(b.values()) for b in output["scope_counts_by_setting"].values()) == 400
    print(json.dumps(output["scope_counts_by_setting"], sort_keys=True))


if __name__ == "__main__":
    main()
