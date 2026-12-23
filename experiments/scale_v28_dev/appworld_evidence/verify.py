from pathlib import Path
import hashlib
import json

from check_derive import main as check_derive

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads((HERE / name).read_bytes())


def main():
    for path, sha in read("delivery.lock.json")["files"].items():
        assert digest(HERE / path) == sha, path
    protocol = read("protocol.lock.json")
    for path, sha in protocol["prior"].items():
        assert digest(EXP / path) == sha, path
    prevdir = EXP / "scale_v27_dev/appworld_scope/witness_81be677/support_structure"
    old = json.loads((prevdir / "result.json").read_bytes())
    oldlock = json.loads((prevdir / "delivery.lock.json").read_bytes())
    assert digest(prevdir / "result.json") in json.dumps(oldlock)
    stats = read("status.json")
    supports = stats["fullcode_supports"]
    assert len(old["models"]) == supports["checked_before_v28"] == 3
    assert sum(x["order_list_gets"] + x["detail_gets"] for x in old["models"].values()) == supports["order_read_calls"] == 53
    assert all(x["receipt_bearing_date_or_order_result_blocks"] == 0 for x in old["models"].values())
    surface = read("surface.json")
    assert surface["public_commit"] == protocol["source_commit"]
    assert set(surface["api_reads"]) == {"show_orders", "show_order"}
    assert surface["response_types"]["OrderItem"]["fields"]["expected_delivery_at"] == "datetime"
    assert surface["response_types"]["OrderResponse"]["fields"]["order_items"] == "list[OrderItem]"
    fixture = read("fixture.json")
    assert fixture["whole_release_sha256"] in protocol["initial_state_public_release"]
    assert fixture["archive_members_decompressed"] == 0 and fixture["task"] == protocol["task"]
    assert fixture["directory_members"]["data/base_dbs/amazon.db"]["bytes"] == 25178112
    assert fixture["directory_members"]["data/tasks/81be677_3/dbs/amazon.jsonl"]["bytes"] == 9355
    alternative = read("alternative.json")
    assert set(alternative["versions"].values()) == {"0.1.0"}
    assert alternative["log_bodies_opened"] == 0 and alternative["candidate_count"] == 1
    assert alternative["native_members"]["logs/environment_io.md"]["bytes"] == 3321
    assert alternative["native_members"]["logs/api_calls.jsonl"]["bytes"] == 453
    assert alternative["print_execute_lines"] == [272, 273]
    assert stats["new_formal_tasks"] == stats["new_evidence_admitted_development_references"] == 0
    check_derive()
    print("Verified previous evidence, source/fixture/alternate metadata, and delivery hashes offline.")


if __name__ == "__main__":
    main()
