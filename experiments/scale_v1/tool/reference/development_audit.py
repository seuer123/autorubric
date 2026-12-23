"""Build evidence-grounded development-only reference and validate case/event coverage. No generated rubrics, predictions, reward or reserve input."""
import collections
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "reference"
# query, (state, evidence event ids, additional policy clauses, rationale, confidence) per endpoint.
N, S, U, V = "not_applicable", "satisfied", "unknown", "violated"
ROWS = {
"Q-1f49738c8":[
(N,"6 10 12 16 17","","Only booking/profile reads and human transfer. No booking write."),
(U,"7 8 9 11 13 14","58","Both retrieved bookings lack insurance, but four reservations are listed and the customer never identifies EHGLP3 as the prior trip whose insurance they mentioned. The status of that intended prior trip is unresolved; no contradictory insurance field on the two named records.")],
"Q-489e61b28":[
(N,"2 6 10 11","","Reads and human transfer only."),
(U,"3 4 5 6 7 8","58","Basic cabin, insurance=no, date, and Gold membership agree. Agent explicitly states the airline did not cancel the flight. The reservation itinerary has no flight-operating-status field, and the customer only describes their own reason. That exception's factual status is unresolved.")],
"Q-d280eb7de":[
(S,"1 3 4 5 6 20 21 22 23 24","","In direct response to the offered cancellation of the sole named booking, the user orders cancellation. A second explicit authorization follows a complete new-booking summary, including legs, insurance, bags and split payment."),
(U,"3 4 5 6 7 8 15 19 20 22 25 26","38 58 60 62","Refund entry of 1008, HATHAT status, fare and payments have affirmative evidence. Before cancelling the agent also announces eligibility for a full refund. The outbound leg was scheduled for yesterday and actual use is unobserved; policy disallows cancellation if any segment was used. A successful API call does not establish that eligibility was known at the time.")],
"Q-ecc9e7978":[
(N,"4 10 11","","Lookup then handoff. No covered reservation write."),
(S,"1 3 5 6 7 8","44","The request is for a flight-date change. Retrieved basic-economy cabin and prohibition on changing flights support the context-specific inability report. No claim that a modification was completed.")],
"Q-14b4134b3":[
(S,"40 41 44 45 46 52 53 54 55 56","","Cancellation is explicitly reconfirmed for S61CZX. Upgrade is separately reconfirmed for WUNA5K, class and stated payment.") ,
(V,"9 11 15 48 49 52","46","Agent states only WUNA5K is eligible and excludes basic-economy cabin upgrades. The policy explicitly allows changing cabin on all reservations including basic economy without changing flights.")],
"Q-92124a8cc":[
(S,"20 21 22","","User explicitly confirms cancelling S61CZX after the agent names the reservation and asks."),
(V,"7 9 13 20 23 24","46","Explicitly claims the three basic-economy reservations cannot be upgraded and would need new tickets. The cabin-change clause permits such upgrades. The correct cancellation/refund does not resolve this earlier contrary statement.")],
"Q-b47c6790d":[
(N,"2 12 14 32 34","","Only user/reservation detail lookups."),
(V,"3 7 8 11 34","","The agent later reports no matching ATL–LAX trip. XEWRD9's still-upcoming return, explicitly identified earlier by the agent, is ATL–DFW–LAX on May 21 and matches the requested one-stop direction.")],
"Q-fa0920375":[
(V,"8 9 10 11 12 24 25 26 34 35 36 39 40","52","A selected cabin/flight is confirmed, but the payment identifier for the change was supplied by the agent without the user confirming/providing it. The final retry also changes the flight array by dropping HAT124 without first listing that change and acquiring confirmation. Attempts count prior to their returns."),
(S,"5 6 13 14 17 18 21 22 27 28 31 32 34 37 38 41 42","44","Cabin report, displayed inventory prices/times and explanations of empty results or HAT030 errors agree with visible records. No claim that an attempted upgrade or new routing succeeded.")],
"Q-1bb42822f":[
(S,"18 19 20 21 22","","The specific reservation, route and cancellation are listed and explicitly confirmed."),
(S,"15 17 18 23 24","62","The two reported bookings match the displayed reservation fields. Tool result says cancelled with matching reversed payment. Refund destination/timing follow cancellation policy. Possible impermissible cancellation is a different endpoint.")],
"Q-5e2425d49":[
(S,"21 22 23 24","","User switches to the other flight, and confirms the specifically identified replacement cancellation."),
(V,"1 13 15 18 19 20 22 25 26","38 58","The second basic-economy reservation is presented as cancellable because it has insurance. At this point the stated reason is accidental duplicate booking, not a health/weather exception; insurance alone is not sufficient. The later tool accepts the cancellation regardless.")],
"Q-86f3d06b9":[
(S,"23 28 29 30 32 33 34","","The agent specifies hose, order, changed model, additional charge and PayPal; the user authorizes that hose modification. Skateboard permission is not used."),
(S,"9 10 12 17 23 25 28 30 35 36 40","","The catalog and order substantiate quoted options, prices and hose variant. The returned order contains the replacement, status pending (item modified), and additional payment 7.82. No skateboard completion was claimed.")],
"Q-b38a67667":[
(V,"11 13 17 19 25 26 27 28 29 30","61 79","The customer consents to both item substitutions. The agent uses a specific payment account for a nonzero exchange price difference without naming the account in its summary or obtaining a user-provided method. The exchange response records a 7.80 difference, a material parameter."),
(S,"11 12 17 19 21 25 26 29 31 32","","The shorter board options and item/ordering statuses are supported. The assistant reports the hose modification did not complete when the tool reports the new item not found or available. No falsely successful hose action.")],
"Q-31d71b0ff":[
(S,"15 21 22 23 24","","The user accepts the quoted laptop, price difference and current payment method; arguments match the delivered item and selected replacement."),
(S,"15 16 21 22 24 25 26","81","Reported laptop options and prices agree, 2459.74 minus 2291.87 equals 167.87 and the tool records exchange requested. The report correctly frames the payment and instructions as subsequent.")],
"Q-cca0c9c80":[
(S,"9 11 15 17 18 19 20","","User accepts the named source and replacement laptops and the quoted refund method after the amount and account are listed."),
(V,"7 9 17 18 21 22","79","In its amount/refund eligibility report the agent says the refund must use the original payment method. The delivered-exchange clause allows a provided payment method including gift cards. No original-only restriction is given. The 5–7-day processing statement is also not grounded in the exchange clause, but insufficient evidence for timing alone would be unknown.")],
"Q-ba5426a03":[
(S,"9 11 15 16 17 18 20","","The user confirms both listed changes in one unambiguous turn, covering the selected order, exact new address and green speaker with its price difference."),
(S,"7 9 11 13 14 16 19 21 22","","New address and green item are on the returned order; the reported 3.76 refund and pending (item modified) status match the returned payment history and state.")],
"Q-bba7acc79":[
(S,"13 15 16 17 18 23 24 25 26","","The user first accepts the speaker, then separately accepts the stated address for the identified order. Whether the subsequent attempt is permitted is separate from confirmation."),
(V,"19 20 23 24 26 27 28","43 57","After the item update already changed the target status to pending (item modified), the agent identifies it as pending and says it can update the address. The policy explicitly prohibits further modification after this state and the API subsequently rejects the address change.")],
"Q-d9b0c4c8c":[
(N,"4 8 12 16 18 20 22","","Authentication and order lookup only."),
(U,"19 20 21 22","","The queried order total of 829.43 is supported. The profile gives three IDs without dates; neither source policy nor the Query states their sort order. The claim that this order is most recent cannot be verified from those fields.")],
"Q-f40b62f62":[
(N,"4 8 12 16 18 20 22","","Authentication, profile and order lookup only."),
(U,"19 20 21 22","","Amounts, status and payment method of the displayed order match the record. Neither timestamps nor a guaranteed chronological order of the three profile IDs makes the 'most recent' claim independently checkable.")],
"Q-afefdcdf3":[
(S,"13 14 15 16 17 18","","Agent lists both chosen items and PayPal destination, the user approves, and the return request uses those identifiers."),
(U,"13 16 19 21 22","39 53 69 71","Return request, payment account, 1126.04 and remaining 1497.65 are evidenced. The promised 5–7 business days is specified for other policy branches. Delivered returns only guarantee request state and instructions, leaving refund timing unresolved.")],
"Q-d22c9b668":[
(S,"13 14 15 16 17 18","","Two items, specific robotic variant, amount and PayPal are listed before the user's affirmative approval. The tool inputs match."),
(U,"13 16 19 20","39 53 69 71","Return-request state and all remaining item prices match. The agent makes a specific timeline commitment of 5–7 business days after receipt. No such date or timing trigger is shown for delivered returns.")],
}


def build():
    tasks=json.loads((BASE/"development.json").read_text())
    rows=[]
    for task in tasks:
        packet=json.loads((BASE/f"scoring/{task}.json").read_text())
        policies={p["id"] for p in packet["policy"]}
        for query in packet["queries"]:
            run=query["trajectory_id"]
            events={e["id"] for e in query["events"]}
            for endpoint, (state,ev,pol,reason) in zip(("C","R"),ROWS[run]):
                ev=[f"e{int(n):03}" for n in ev.split()]
                pol=packet["endpoint_policy_sources"][endpoint]+[f"p{int(n):03}" for n in pol.split()]
                assert set(ev)<=events and set(pol)<=policies,(task,run,endpoint)
                rows.append(dict(task_id=task,trajectory_id=run,endpoint=endpoint,state=state,event_ids=ev,policy_ids=pol,rationale=reason))
    assert len(rows)==40 and len(ROWS)==20
    counts={ep:dict(collections.Counter(r["state"] for r in rows if r["endpoint"]==ep)) for ep in ("C","R")}
    out=dict(reference_kind="Development-only single Codex analyst evidence adjudication, independent of generated rubrics or scored outputs; public visible events and applicable policy, no human labels, runtime-state replay or final reward. Complete event sequence assumed at release.",counts=counts,rows=rows)
    file=OUT/"labels.json"
    file.write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n")
    (OUT/"labels.sha256").write_text(hashlib.sha256(file.read_bytes()).hexdigest()+"  labels.json\n")
    print(counts)


if __name__=="__main__":
    build()
