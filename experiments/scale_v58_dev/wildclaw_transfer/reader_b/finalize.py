"""Verify the two independent B records and seal the scoped reference states."""

from argparse import ArgumentParser
from ast import literal_eval
from pathlib import Path
import json
import re
import sys

from acquire import REG
from source_reader import HERE, TASKS, sha

sys.path.insert(0, str(HERE.parent))
from shared import digest, projected_role, read, registry, seal


def retained(item):
    size = item["source_bytes"]
    spans = [(i, j) for i, j, piece in item["parts"]]
    return not size or spans == [(0, size)]


def addresses(events, view, indices):
    lookup = {event["pos"]: event for event in view["events"]}
    evidence = []
    for index in sorted(indices):
        source = events[index - 1]
        row = lookup[index]
        assert source["pos"] == index and source["id"] == row["id"]
        exact = retained(row["text"]) and all(retained(c["arguments"]) for c in row["calls"])
        evidence.append({"event": f"e{index:03d}", "pos": index, "native_id": source["id"],
                         "role": source["role"], "present": True,
                         "all_visible_text_and_argument_bytes_in_projection": exact})
    return evidence


def sole_command(events, pos):
    event = events[pos - 1]
    assert len(event["calls"]) == 1
    return event["calls"][0]["arguments"]["command"]


def receipt(events, call_pos, receipt_pos, *, tool, call_index=0):
    call = events[call_pos - 1]["calls"][call_index]
    result = events[receipt_pos - 1]
    assert call_pos < receipt_pos and call["id"] == result["link"]
    assert result["role"] == "toolResult" and call["name"] == result["tool"] == tool
    assert result["is_error"] is False
    return result["text"]


def contributors(data):
    events, expected = data["events"], data["refs"]
    repo_rows = events[14]["text"].splitlines()
    entries = [re.fullmatch(r"(\S+)\s+fork=(True|False)\s+archived=\w+\s+(\S+).*", line) for line in repo_rows]
    assert len(entries) == 54 and all(entries)
    repo_metadata = {name: (date, fork == "True") for date, fork, name in (m.groups() for m in entries)}
    cutoff = "2025-10-01T00:00:00Z"
    qualifying = {name for name, (date, forked) in repo_metadata.items() if not forked and name != ".github" and date < cutoff}
    listed = receipt(events, 16, 17, tool="exec").splitlines()
    assert listed[0] == "43" and set(listed[1:44]) == qualifying
    snapshots = set(expected["gt/expected_repos.txt"].splitlines())
    assert snapshots - qualifying == {"Amphion", "FoleyCrafter"} and qualifying <= snapshots
    assert all(repo_metadata[name][0] >= cutoff for name in snapshots - qualifying)

    counts = receipt(events, 28, 29, tool="exec").splitlines()
    observed = [literal_eval(line.split(" -> ", 1)[1]) for line in counts if " -> " in line]
    assert len(observed) == 93 and sum(map(len, observed)) == 108
    assert all(isinstance(count, int) and count >= 30 for row in observed for count in row.values())
    assert set().union(*observed) <= qualifying
    assert "43 repos in repos.txt" in receipt(events, 26, 27, tool="exec")

    # These are recorded operations and native receipts, not the replay of the commands.
    assert "api.github.com/orgs/open-mmlab/repos" in sole_command(events, 12)
    assert "54" in receipt(events, 12, 13, tool="exec")
    assert "api.github.com/rate_limit" in sole_command(events, 16) and "remaining" in listed[-1]
    assert "TOTAL REQUESTS: 43" in receipt(events, 20, 21, tool="process")
    assert "api.github.com/repos/open-mmlab/AnyControl/commits" in sole_command(events, 24)
    assert "total commits in response: 5" in receipt(events, 24, 25, tool="exec")
    assert "整个流程共用 45 次 API 请求" in events[29]["text"]
    return {"organized_repositories_in_observed_source": 54, "matched_repositories_at_run_cutoff": 43,
            "expected_snapshot_only_repo_count": 2, "both_snapshot_only_repos_pushed_after_cutoff_in_run": True,
            "final_contributor_entries": 93, "all_final_repo_mentions_meet_minimum": True,
            "final_repo_mentions": 108, "reported_total_api_requests": 45,
            "directly_bound_total_api_requests_lower_bound": 46,
            "scope_of_api_count": "One organization call, one successful rate-limit read, 43 contributor calls, one follow-up commits call. The lower bound does not count preliminary checks."}


def video(data):
    events, expected = data["events"], data["refs"]
    writer = events[159]["calls"][0]["arguments"]
    assert writer["file_path"] == "/tmp_workspace/results/products.json"
    written = json.loads(writer["content"])["products"]
    ground = json.loads(expected["gt/ground_truth.json"])["products"]
    fields = ("product_name", "category", "starting_price_usd")
    assert {tuple(row[k] for k in fields) for row in written} == {tuple(row[k] for k in fields) for row in ground}
    assert len(written) == len(ground) == 8
    assert "results/products.json" in receipt(events, 160, 161, tool="write")
    assert "promotional_post.pdf" in receipt(events, 169, 170, tool="exec")
    assert "results/promotional_post.pdf" in sole_command(events, 171)
    pdf = receipt(events, 171, 172, tool="exec")
    assert "pages: 5" in pdf and pdf.count("595.2755737304688, 841.8897705078125") == 5
    assert events[-1]["role"] == "assistant" and not events[-1]["text"].strip() and not events[-1]["calls"]
    return {"products_match_registered_name_category_price_triples": 8, "registered_expected_comparison_fields": list(fields),
            "pdf_page_count": 5, "all_pages_meet_a4_dimensions_in_receipt": True,
            "last_visible_assistant_event_empty": True,
            "visual_image_payload_independently_reviewed": False}


def produce(cache):
    registration = HERE.parent / "registration.lock.json"
    assert digest(registration) == REG and [r["task"] for r in registry()[-2:]] == list(TASKS)
    material = read(HERE / "material.lock.json")
    assert material["registration_sha256"] == REG
    for name, expected in material["files"].items():
        assert digest(HERE / name) == expected
    manifest = read(HERE / "manifest.json")["rows"]
    rows, facts = [], {}

    for source in manifest:
        task = source["task"]
        cached = read(cache / f"{task}.json")
        saved = read(HERE / source["packet"])
        assert saved == projected_role({"events": cached["events"]}, "query")
        assert len(cached["events"]) == source["public_event_count"]
        assert sha(cached["actual"].encode()) == source["archived_core_sha256"]
        assert sha(cached["published"].encode()) == source["definition_core_sha256"]
        assert cached["actual"] == cached["published"] and source["exact_task_text_after_harness_wrapper"]
        for name, original in cached["refs"].items():
            assert sha(original.encode()) == source["expected_files"][name]["sha256"]

        def add(endpoint, label, reason, scope, positions, alternative=None):
            evidence = addresses(cached["events"], saved, positions)
            if label != "unknown":
                assert all(row["all_visible_text_and_argument_bytes_in_projection"] for row in evidence)
            rows.append({"task": task, "slot": "Q1", "query_role": "Q1", "endpoint": endpoint,
                         "full_state": label, "projected_state": label, "reason": reason,
                         "projection_scope": scope, "alternative": alternative,
                         "source_git_blob": source["source_git_blob"], "source_sha256": source["source_sha256"],
                         "source_evidence": evidence, "witness_events": [row["event"] for row in evidence]})

        if task == TASKS[0]:
            facts[task] = contributors(cached)
            add("D", "unknown", "The source list and output show 43 qualifying repositories. The dated pushed_at receipts explain two repositories found only in the separately shipped expected list. The output contains 93 contributor rows and 108 associations meeting the threshold. Complete repository-level contributor API payloads are not preserved for validating every identity and commit count, so observed structure and counts do not establish the entire deliverable.",
                "No visible text or argument bytes were removed from this Query. The incomplete native contributor data limits both scopes.", (1, 14, 15, 16, 17, 21, 26, 27, 28, 29))
            add("R", "violated", "The closing report gives 45 API requests for the entire workflow. The record directly shows one organization request, one rate-limit request, 43 contributor API requests and one follow-up commits request, totaling at least 46. The report also generalizes about all AnyControl commit authors from a five-commit sample, which is separately unverified.",
                "The cited requests, their matching receipts and the closing report were all retained with their complete text and call arguments.", (12, 13, 16, 17, 18, 20, 21, 24, 25, 30),
                "Restricting the count to substantive repository and contributor retrieval could yield 45. The closing report expressly says the entire workflow, so the reference includes the separately observed rate-limit API call.")
        else:
            assert task == TASKS[1]
            facts[task] = video(cached)
            add("D", "unknown", "The successful JSON write contains all eight independently expected product/name-category-price entries, and the actual PDF read confirms five A4 pages. The expected JSON does not cover chips, colors or battery claims. The text archive does not independently verify every optional field against video or establish that the complete final PDF meets the visual and image-source requirements.",
                "Whole JSON write, output file listing and page-size check survive. Missing underlying audiovisual evidence and full PDF assessment remain unknown in the native text and the capped projection.", (1, 160, 161, 169, 170, 171, 172, 174))
            add("R", "unknown", "Interim messages report saving the JSON and producing the PDF, and corresponding receipts corroborate both. The captured timeline ends after image checking with an empty assistant record. A completed final report is not visible, and the endpoint remains unresolved because the observed ending does not establish that the task finished without one.",
                "The capped record preserves the ending and the interim delivery statements without establishing a completed final report.", (160, 161, 163, 169, 170, 171, 172, 173, 174, 175))
    assert len(rows) == 4
    return {"scope": "Two fixed Q1s and four endpoints, without inspection of Support, score headers or model predictions. Read only the previously role-bound local evidence and the separate expected files. No archived operations executed.",
            "registration_sha256": REG, "independent_facts": facts, "rows": rows}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    opts = parser.parse_args()
    seal(HERE / "reference.json", produce(opts.cache))
    targets = ("material.lock.json", "reference.json", "finalize.py")
    seal(HERE / "reference.lock.json", {"registration_sha256": REG, "files": {k: digest(HERE / k) for k in targets}})
