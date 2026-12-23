"""Join the sealed Support and Query admission fingerprints, without using ratings."""

from collections import Counter

from register import HERE, REPO, bind, digest, put, read


SUPPORT = HERE / "oro_support"
QUERY = HERE / "oro_query"


def verify(path, base):
    value = read(path)
    for name, expected in value["files"].items():
        selected = (base / name).resolve()
        assert selected.is_relative_to(base) and digest(selected) == expected, name
    return value


def join():
    root = HERE / "admission.lock.json"
    verify(root, REPO)
    h = digest(root)
    sfile, qfile = SUPPORT / "support.lock.json", QUERY / "delivery.lock.json"
    assert verify(sfile, SUPPORT)["root_design_sha256"] == h
    assert verify(qfile, REPO)["bound_root_sha256"] == h
    roster = read(HERE / "roster.json")["tasks"]
    supports = read(SUPPORT / "admission.json")["tasks"]
    choices = read(SUPPORT / "selection.json")["tasks"]
    tasks, totals = {}, Counter()
    for row in roster:
        key = row["task"]
        s, choice = supports[key], choices[key]
        q = read(QUERY / "admission" / f"{key}.json")
        assert q["task"] == key and q["query"] == row["held_out_query"]["episode"] and q["root_lock"] == h
        reasons = []
        if not s["ready"]:
            reasons.append("three_distinct_supports_with_common_request_unavailable")
        eligibility = {"independent_query": q["status"] == "ready", "first_request_same_all_roles": False,
                       "query_duplicate_support": None, "three_distinct_supports": s["ready"]}
        project = None
        if eligibility["independent_query"]:
            n = QUERY / "native" / f"{key}.json"
            path = QUERY / "scoring" / f"{key}.json"
            assert digest(n) == q["native_sha256"] and digest(path) == q["table_sha256"]
            summary = read(n)
            assert summary["source_binding"]["identity"] == row["held_out_query"]
            assert summary["source_binding"]["publisher_task_row_sha256"] == row["metadata"]["role_source_row_sha256"]
            eligibility["first_request_same_all_roles"] = bool(s["initial_request_sha256"] and
                s["initial_request_sha256"] == q["projection_audit"]["first_user_sha256"])
            eligibility["query_duplicate_support"] = summary["visible_sha256"] in {
                info.get("visible_sha256") for info in s["roles"].values()}
            if not eligibility["first_request_same_all_roles"]:
                reasons.append("exact_common_public_start_not_verified")
            if eligibility["query_duplicate_support"]:
                reasons.append("query_duplicates_support")
            project = {"native_sha256": q["native_sha256"], "scoring_sha256": q["table_sha256"],
                       "empty_rubric_bytes": q["v31_table"]["empty_rubric_prompt_bytes"],
                       "raw_empty_rubric_bytes": q["raw_allowed_view"]["empty_rubric_prompt_bytes"],
                       "v30_empty_rubric_bytes": q["v30_common_view"]["empty_rubric_prompt_bytes"],
                       "published_terminal_class_receipt_last": q["projection_audit"]["literal_last_event_is_terminal_operation_receipt"],
                       "search_filter_omitted_rows": q["final_search_filter_censored_rows"]}
        else:
            reasons.append("query_projection_unavailable")
        admitted = not reasons
        if admitted:
            assert choice["eligible_pairs"] == 3 and choice["pool_count"] == 3
        tasks[key] = {"task": key, "query": q["query"], "admitted": admitted, "reasons": reasons,
                      "role_checks": eligibility, "view_budget": project,
                      "cross_support_shared_prewrite_reads": len(s["prewrite_receipt_fingerprints_shared_across_three"]),
                      "same_source_initial_runtime_snapshot": None}
        totals.update({"planned": 1, "admitted": admitted, "query_ready": eligibility["independent_query"],
                       "support_ready": s["ready"], "admitted_evidence_pair_differs_from_coverage": admitted and choice["changed"],
                       "shared_prewrite_read_across_three_supports": bool(s["prewrite_receipt_fingerprints_shared_across_three"]),
                       "ready_table_empty_rubric_fits": bool(project and project["empty_rubric_bytes"] <= 160000)})
    result = HERE / "material.json"
    put(result, {"tasks": tasks, "totals": dict(totals),
                 "scope": "Admission joins only identity, initial-request and visible-history fingerprints. Size cannot exclude a task at this stage. No endpoint label or method prediction is read. Dynamic full initial snapshots are unavailable."})
    put(HERE / "material.lock.json", {"files": bind([root, sfile, qfile, result, HERE / "material_gate.py"])})
    print("Joint material admission", dict(totals), flush=True)


if __name__ == "__main__":
    join()
