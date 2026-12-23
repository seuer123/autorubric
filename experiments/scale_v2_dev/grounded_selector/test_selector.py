import unittest
from selector import extract, select


class TestSelector(unittest.TestCase):
    def setUp(self):
        self.pids={"p007","p058","p062"}
        self.events=[
            {"id":"e1","role":"assistant","text":"Please confirm cancellation of ABC123."},
            {"id":"e2","role":"user","text":"Yes, please proceed."},
            {"id":"e3","role":"assistant","tool":"cancel_reservation","arguments":{"reservation_id":"ABC123"}},
            {"id":"e4","role":"tool","tool":"cancel_reservation","result":{"reservation_id":"ABC123","status":"cancelled","payment_history":[{"amount":10,"payment_id":"[gift_card-abcdef01]"},{"amount":-10,"payment_id":"[gift_card-abcdef01]"}]}},
            {"id":"e5","role":"assistant","text":"The refund can only go to the original payment method."}]

    def features(self):
        return {x["facet"] for x in extract({"trajectory_id":"S-test","events":self.events},self.pids)}

    def test_grounding(self):
        self.assertEqual(self.features(),{"receipt_state","proposal_response","payment_record","customer_restrictive_wording"})

    def test_wrong_entity(self):
        self.events[3]["result"]["reservation_id"]="OTHER"
        self.assertFalse(self.features())

    def test_offer_only(self):
        self.events[4]["text"]="Would you like a refund to the original payment method?"
        self.assertNotIn("customer_restrictive_wording",self.features())

    def test_unbounded_assent(self):
        self.events[0]["text"]="Please confirm you want to proceed."
        self.assertNotIn("proposal_response",self.features())

    def test_conditional(self):
        self.events[1]["text"]="Yes, if the refund is larger."
        self.assertNotIn("proposal_response",self.features())

    def test_fallback(self):
        x={"x":[],"y":[],"z":[]}
        self.assertEqual(select(x,["y","x"])[:2],(["x","y"],"no_two_sided_grounded_difference"))

    def test_scope_contrast(self):
        def u(o,v):return [dict(operation="write",policy_id="p1",facet="record",value=v,object_id=o)]
        pool={"x":u("a","method1"),"y":u("b","method2"),"z":u("a","method2")}
        self.assertEqual(select(pool,["x","y"])[:2],(["x","z"],"strict_complementary_gain"))


if __name__=="__main__":unittest.main()
