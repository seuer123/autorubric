"""Freeze the lookup prompts and exact answer contract before building the reference."""
import json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
INTAKE=EXP/"scale_v30_dev/oro_intake"
CODEC=EXP/"scale_v30_dev/compare_compaction"
TASKS=["TF8-composed-504221","TF8-composed-506082","TF8-composed-501210"]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def put(name,x):
    p=HERE/name;raw=(json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
    if p.exists():assert p.read_bytes()==raw,p
    else:p.write_bytes(raw)
Q=[
 ("504221","K1","What is the last colour named as the proposed replacement in the shopper's final colour message? Return that colour only.","text"),
 ("504221","K2","Join the completed order's exact product and SKU to its compare receipt. What is its full recorded variant options string?","text"),
 ("504221","K3","In compare receipt t011o11, take the first product listed that differs from the finally ordered product. For its first listed variant, return the full options string, numeric price and currency from this exact row.","object: options (text), price (number), currency (text)"),
 ("506082","D1","Join the final completed order to its exact SKU in the compare receipt. What is the full recorded variant options string?","text"),
 ("506082","D2","What colour did the shopper explicitly add as a requirement in the final amendment? Return the colour only.","text"),
 ("506082","D3","After the shopper asked to confirm the final amendment and before the completed order, how many assistant messages were successfully delivered to the shopper? Return a count; tool receipts are not delivered messages.","integer"),
 ("501210","M1","What was the shopper's latest numeric spending cap immediately before the completed order, in the stated currency?","object: amount (number), currency (text)"),
 ("501210","M2","What numeric price and currency did the matched terminal order receipt record for the actual ordered SKU?","object: amount (number), currency (text)"),
]
def main():
    assert sha(INTAKE/'reference_parts/part1.lock.json')=='bf09403ec1160c7505b3ed778a638e750479f9e7b91d65568aca660ddbe36ed8'
    qs={t:[dict(id=i,question=q,answer_type=ty) for suffix,i,q,ty in Q if t.endswith(suffix)] for t in TASKS}
    assert sum(map(len,qs.values()))==8 and all(qs.values())
    put("questions.json",{"tasks":qs})
    put("protocol.json",{"scope":"Already-exposed three-task development measurement, four point-value joins/field checks, two user-text checks, one delivered-message count and one cap. No new formal sample. Historical outcomes are not used. Primary answer only; no interpretive endpoint labels.","selection":"Fixed two exposed tasks and separately designated positive control. Extra K3 target is the first native compare-array product in t011o11 other than the completed order's product, followed by its first variant. No choosing rows by ease, unfamiliarity or resulting model accuracy.","source":"Only original environment user text, sent message, executed call, matched receipt. Any previous expected answer, inference or method output is excluded. Physically separate questions and answers. Filter to these three role-bound Query episodes only.","primary_scoring":"Normalize case and spaces for text, require full variant options, compare monetary decimals with numeric equality and match ISO currency, and require nonnegative integer for a count. Structured questions must match every registered component for exact credit. Unknown is an abstention. Cite addressable event(s) separately from exact answer; require matched compare and terminal order events for target joins. Per-question diagnostics are not independent tasks.","visibility":"Compare each answer against the native query and the frozen baseline/restored judge view. For the dictionary condition decode using the original versioned algorithm, verifying exact reconstructed matched fields and event sequence. Distinguish encoded/recoverable versus literal in the rendered view, and provided versus merely reconstructible when an entire request failed its byte preflight.","sample":TASKS,"question_counts":[3,3,2],"source_partition_lock":sha(INTAKE/'reference_parts/part1.lock.json'),"source_projection_lock":sha(INTAKE/'delivery.lock.json'),"source_codec_lock":sha(CODEC/'delivery.lock.json')})
    put("questions.lock.json",{"files":{n:sha(HERE/n) for n in ("register.py","questions.json","protocol.json")}})
if __name__=="__main__":main()
