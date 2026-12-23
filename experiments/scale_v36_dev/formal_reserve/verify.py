from pathlib import Path
from hashlib import sha256
import json

P = Path(__file__).resolve().parent
lock = json.loads((P / "delivery.lock.json").read_bytes())
assert all(
    sha256((P / f).read_bytes()).hexdigest() == h for f, h in lock["files"].items()
)
d = json.loads((P / "inventory.json").read_bytes())
assert [d[k]["count"] for k in ["AgentChangeBench", "ORO", "STATE", "ALFWorld"]] == [
    24,
    19,
    14,
    53,
]
assert d["ORO"]["matched_registered_roles"] == 76 and all(
    x["support_count"] == 3 for x in d["ORO"]["rows"]
)
assert d["AgentChangeBench"]["proxies_unseen_in_used"] == 0 and all(
    x["query_source_model_disjoint"] for x in d["AgentChangeBench"]["roles"]
)
assert all(
    x["distinct_query_trials_vs_supports"] and x["shared_prior_read_signatures"] == 1
    for x in d["STATE"]["rows"]
)
assert d["ALFWorld"]["class_split_groups_unseen_vs_dev"] == 5
print("Verified stratified protected counts: 24, 19, 14, 53.")
