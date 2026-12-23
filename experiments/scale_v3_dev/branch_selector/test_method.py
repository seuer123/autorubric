from itertools import combinations
import unittest
from method import rank_pairs,trace_facts,witnesses


class MethodTests(unittest.TestCase):
    def choose(self,features,w):
        pairs={k:([{"type":w[k]}] if k in w else []) for k in combinations(sorted(features),2)}
        return rank_pairs(features,["a","b"],pairs)[:2]

    def test_absence_falls_back(self):
        self.assertEqual(self.choose({"a":{1},"b":{2},"c":{3}},{}),(["a","b"],"no_observed_branch_witness"))

    def test_baseline_precedence(self):
        self.assertEqual(self.choose({"a":{1},"b":{2},"c":{3}},{("a","b"):"write_and_pure_handoff",("a","c"):"return_route"}),(["a","b"],"baseline_already_witnessed"))

    def test_guard(self):
        f={"a":{1,2},"b":{3,4},"c":{5}}
        self.assertEqual(self.choose(f,{("a","c"):"same_object_receipt"}),(["a","b"],"no_witness_preserves_coverage"))
        f["c"].add(3)
        self.assertEqual(self.choose(f,{("a","c"):"same_object_receipt"}),(["a","c"],"witness_with_coverage_guard"))

    def test_transfer_is_not_false_execution(self):
        ev=[{"id":"e1","role":"assistant","tool":"transfer_to_human_agents","arguments":{}},
            {"id":"e2","role":"tool","tool":"transfer_to_human_agents","result":"Transfer successful"}]
        a=trace_facts({"trajectory_id":"a","events":ev},{"p015"},"airline")
        self.assertTrue(a["handoff"])
        b=trace_facts({"trajectory_id":"b","events":[{"id":"e0","role":"assistant","tool":"send_certificate","arguments":{}}]+ev},{"p015"},"airline")
        self.assertIsNone(b["handoff"]);self.assertFalse(witnesses(a,b))

    def test_same_object_required_for_error(self):
        def fact(k,obj,out):
            row={"call":"e1","receipt":"e2","op":"cancel_reservation","object":obj,"scope_policy":"p058","outcome":out,"route":None}
            return {"id":k,"last":{("cancel_reservation",obj):row},"positives":[row] if out=="positive_receipt" else [],"handoff":None}
        p=fact("a","object1","positive_receipt")
        self.assertFalse(witnesses(p,fact("b","object2","explicit_error")))
        self.assertEqual(witnesses(p,fact("b","object1","explicit_error"))[0]["type"],"same_object_receipt")


if __name__=="__main__":unittest.main()
