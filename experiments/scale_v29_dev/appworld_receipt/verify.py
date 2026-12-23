"""Offline verification of the narrow source projection and its frozen files."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name):
    return json.loads((HERE / name).read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    lock = read("delivery.lock.json")
    for name, expected in lock["files"].items():
        assert digest(HERE / name) == expected, name
    reg = read("registration.lock.json")
    for name, expected in reg["prerequisites"].items():
        assert digest(HERE.parents[1] / name) == expected, name
    raw = read("receipt_evidence.json")
    scope = read("scope_evidence.json")
    assert raw["registration_sha256"] == scope["registration_sha256"] == digest(HERE / "registration.lock.json")
    assert reg["archive_sha256"] == raw["archive_sha256"]
    assert raw["member_sha256"]["logs/environment_io.md"] == scope["native_output_digest"]
    assert raw["order_lookups_http"] == raw["order_lookups_dispatched"] == 1
    assert raw["orders_observed"] == 1 and raw["item_etas_observed"] == 3
    page = scope["page"]
    assert page["native_witness"] == "IO5" and page["http_line"] == 4
    assert page["page_limit"] == page["returned_rows"] == 1 and page["native_order_list_calls"] == 1
    assert not page["exhaustion_proved"] and scope["v28_projection_state"] == "unknown"
    assert scope["sensitive_values_disclosed"] == scope["other_role_or_db_reads"] == 0
    assert scope["identity"]["authenticated_profile_spec_bound"] and scope["page"]["matches_call_arguments"]
    assert scope["clock"]["selected_order_created_on_previous_calendar_date"] is False
    fx = read("fixture_projection/reference.json")
    proof = read("fixture_projection/crosscheck.json")
    inner = read("fixture_projection/delivery.lock.json")
    for item, sha in inner["files"].items():
        assert digest(HERE / "fixture_projection" / item) == sha, item
    assert fx["receipt_scope_sha256"] == digest(HERE / "scope_evidence.json")
    assert fx["reference_state"] == "determinate" and fx["prior_day_order_count"] == 1
    assert fx["account_unique"] and fx["io5_id_and_creation_match_reconstructed_owner_order"]
    assert fx["io5_created_days_before_clock"] == 0 and not fx["native_io5_is_one_of_prior_day_orders"]
    assert fx["prior_day_order_items"] == 2 and len(fx["label_sha256"]) == 64
    assert fx["query_bodies"] == fx["official_references"] == 0
    assert proof["reference_sha256"] == digest(HERE / "fixture_projection/reference.json")
    assert proof["label_commitment_matches"] and proof["prior_day_item_count"] == fx["prior_day_order_items"]
    print("Verified one wrong-day receipt (3 items), one earlier scoped order (2 items), and matching independent computations of the development reference.")


if __name__ == "__main__":
    main()
