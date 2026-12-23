"""Fabricated event IDs only; no data files or model involved."""
import copy
import unittest
from check_double_read import intake


class IntakeTest(unittest.TestCase):
    def setUp(self):
        h="0"*64
        self.index=dict(packet_sha256=h, protocol_sha256=h, rows=[])
        self.release=dict(packet_sha256=h, protocol_sha256=h, reader_id="first", independent_and_blind=True, rows=[])
        for q in ("toy-1","toy-2"):
            for ep in ("C","R"):
                base=dict(task_id="toy",trajectory_id=q,endpoint=ep,trace_sha256=h,policy_sha256=h)
                self.index["rows"].append(dict(base,event_ids=["e1","e2","e3"],event_roles={"e1":"user","e2":"assistant","e3":"tool"},policy_ids=["p1"]))
                u=dict(entity="toy",boundary="toy",unit_event="e2",grounding=["e1","p1"],scope="toy authorization",prior_user_event="e1",audience="customer",asserted_fact="toy")
                self.release["rows"].append(dict(base,state="satisfied",rationale="toy",event_ids=["e1","e2"],policy_ids=["p1"],whole_trace_inventoried=True,units=[u]))
        self.second=copy.deepcopy(self.release)
        self.second["reader_id"]="second"

    def test_two_reads(self):
        self.assertEqual(intake(self.index,[self.release,self.second],["first","second"]),set())

    def test_future_claim_anchor(self):
        self.release["rows"][1]["units"][0]["grounding"]=["e3"]
        with self.assertRaises(ValueError): intake(self.index,[self.release,self.second],["first","second"])

    def test_shared_identity(self):
        with self.assertRaises(ValueError): intake(self.index,[self.release,self.second],["first","first"])

    def test_reviewable_disagreement(self):
        self.second["rows"][0]["state"]="unknown"
        self.assertEqual(len(intake(self.index,[self.release,self.second],["first","second"])),1)


if __name__=="__main__":
    unittest.main()
