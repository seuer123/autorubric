"""Conservative support-side extractor. It records observable, policy-anchored evidence, never C/R labels."""
from collections import defaultdict
from decimal import Decimal
from itertools import combinations
import re

BRANCHES = {
    "cancel_reservation": ("reservation_id","cancelled","p007","p062",None),
    "cancel_pending_order": ("order_id","cancelled","p011","p039",("pending","p035")),
    "modify_pending_order_items": ("order_id","pending (item modified)","p011","p061",("pending","p043")),
    "return_delivered_order_items": ("order_id","return requested","p011","p069",("delivered","p065")),
    "exchange_delivered_order_items": ("order_id","exchange requested","p011","p079",("delivered","p075")),
}
STATE_RULE={"cancel_reservation":"p058","cancel_pending_order":"p039","modify_pending_order_items":"p057","return_delivered_order_items":"p071","exchange_delivered_order_items":"p081"}
VERB={"cancel_reservation":"cancel", "cancel_pending_order":"cancel", "modify_pending_order_items":"modif|chang|switch|replac",
      "return_delivered_order_items":"return", "exchange_delivered_order_items":"exchang"}
PAYMENT = re.compile(r"^\[(gift_card|credit_card|paypal|debit_card|certificate|travel_certificate)-[a-f0-9]+\]$",re.I)
METHOD = r"(?:original (?:payment method|payment|form of payment)|gift card|credit card|paypal)"
RESTRICTION = re.compile(r"\b(?:only (?:be (?:issued|sent|refunded|processed|returned) )?(?:(?:to|with|via|through|using|on) )?(?:(?:the|your|an?) )?"+METHOD+r"|(?:must|can only|cannot) (?:be (?:issued|refunded|processed|returned|sent) |go |use |choose |be made )?(?:(?:back )?to |via |using |through )?(?:(?:the|your|an?) )?"+METHOD+r")\b",re.I)
ASSENT=re.compile(r"^\s*(?:yes\b|i confirm\b|go ahead\b|please (?:go ahead|proceed)\b|that(?:'s| is) correct\b)",re.I)
QUALIFIER=re.compile(r"\b(?:if|unless|but|instead|rather|except|actually|only if|as long as|before)\b|\?",re.I)
CHANGE=re.compile(r"\b(?:instead|rather than|actually|switch to|change (?:it|that) to)\b",re.I)
MONEY=re.compile(r"\b(?:refund|payment|price difference|charge|exchange difference)\b",re.I)


def dec(v):
    if isinstance(v,(int,float)) and not isinstance(v,bool):
        return Decimal(str(v)).quantize(Decimal("0.01"))
    return None


def payment_type(token):
    m=PAYMENT.fullmatch(str(token))
    return m.group(1).lower() if m else None


def state_link(op,args,ret):
    id_key,expected,*_=BRANCHES[op]
    if not isinstance(ret,dict) or not args.get(id_key) or ret.get(id_key)!=args[id_key] or ret.get("status")!=expected: return False
    if op.startswith(("exchange_","return_","modify_")):
        old=args.get("item_ids")
        if not isinstance(old,list) or not old: return False
        if op.startswith("return_"): return ret.get("return_items")==old
        new=args.get("new_item_ids")
        if not isinstance(new,list) or not new or len(old)!=len(new): return False
        if op.startswith("exchange_"):
            return ret.get("exchange_items")==old and ret.get("exchange_new_items")==new
        returned={v.get("item_id") for v in ret.get("items",[]) if isinstance(v,dict)}
        return all(i in returned for i in new)
    return True


def selected_payment(op,args,ret,prior):
    """Return only payment entries grounded in the applicable concrete write receipt."""
    method=args.get("payment_method_id")
    typ=payment_type(method)
    if op=="exchange_delivered_order_items" and typ and ret.get("exchange_payment_method_id")==method:
        amount=dec(ret.get("exchange_price_difference"))
        return [(typ,method,amount,"exchange_difference_recorded")] if amount is not None else []
    if op=="return_delivered_order_items" and typ and ret.get("return_payment_method_id")==method:
        return [(typ,method,None,"return_method_recorded")]
    history=ret.get("payment_history")
    if not isinstance(history,list):return []
    if op=="cancel_reservation":
        # A matched same-instrument, same-magnitude positive/negative pair.
        found=[]
        for n in history:
            if not isinstance(n,dict):continue
            instrument=n.get("payment_id");v=dec(n.get("amount"));family=payment_type(instrument)
            if not family or v is None or v>=0:continue
            if any(isinstance(x,dict) and x.get("payment_id")==instrument and dec(x.get("amount"))==-v for x in history):
                found.append((family,instrument,-v,"original_instrument_reversal"))
        return found
    if not prior:return []
    earlier=prior["result"].get("payment_history")
    if not isinstance(earlier,list) or history[:len(earlier)]!=earlier:return []
    paid={x.get("payment_method_id") for x in earlier if isinstance(x,dict) and x.get("transaction_type")=="payment"}
    found=[]
    for x in history[len(earlier):]:
        if not isinstance(x,dict):continue
        m=x.get("payment_method_id");v=dec(x.get("amount"));family=payment_type(m);tx=x.get("transaction_type")
        if not family or v is None or tx not in ("payment","refund"):continue
        if op=="modify_pending_order_items" and m==method: found.append((family,m,v,"new_"+tx+"_entry"))
        if op=="cancel_pending_order" and tx=="refund" and m in paid:found.append((family,m,v,"original_instrument_refund"))
    return found


def extract(trace,policy_ids):
    events=trace["events"]; units=[]; prior={}
    for i,e in enumerate(events):
        op=e.get("tool","")
        if e.get("role")=="tool" and op in {"get_order_details","get_reservation_details"}:
            result=e.get("result")
            if isinstance(result,dict):
                key="order_id" if op=="get_order_details" else "reservation_id"
                if result.get(key):prior[key,result[key]]=e
        if e.get("role")!="assistant" or not op:continue
        args=e.get("arguments",{})
        read=None
        if op.startswith(("cancel_","modify_","exchange_","return_","book_","update_")):
            # Even a failed/unsupported intervening mutation breaks the before/after inference.
            keys=[(k,args[k]) for k in ("order_id","reservation_id") if isinstance(args,dict) and isinstance(args.get(k),str)]
            if keys:
                for k in keys:
                    prior_record=prior.pop(k,None)
                    if op in BRANCHES and k[0]==BRANCHES[op][0]:read=prior_record
            else:prior.clear()
        if op not in BRANCHES or i+1>=len(events):continue
        nex=events[i+1]
        if not isinstance(args,dict) or nex.get("role")!="tool" or nex.get("tool")!=op:continue
        ret=nex.get("result"); idkey,status,confirmation,payrule,pre=BRANCHES[op]
        if not state_link(op,args,ret):continue
        obj=args[idkey]
        def add(rule,facet,value,anchors,detail):
            assert rule in policy_ids
            units.append(dict(trajectory_id=trace["trajectory_id"],policy_id=rule,operation=op,object_id=obj,facet=facet,value=value,
                              event_ids=list(dict.fromkeys([*anchors,e["id"],nex["id"]])),details=detail))
        add(STATE_RULE[op],"receipt_state",status,[],{"source_field":"status","argument_object_field":idkey})
        if pre and read and read["result"].get("status")==pre[0]:
            add(pre[1],"read_then_write",pre[0],[read["id"]],{"source_field":"status","write_receipt_state":status})
        payments=selected_payment(op,args,ret,read)
        for typ,method,amount,kind in payments:
            anchors=[read["id"]] if read and op in ("cancel_pending_order","modify_pending_order_items") else []
            add(payrule,"payment_record",kind+"/"+typ,anchors,{"instrument":method,"amount":str(amount) if amount is not None else None})
        # No assertion about complete confirmation: both the proposal and response must be local and entity-bound.
        if i>=2:
            prop,user=events[i-2:i];text=prop.get("text","");reply=user.get("text","")
            keys=[obj]+args.get("item_ids",[])+args.get("new_item_ids",[])
            bound=next((str(x) for x in keys if str(x) in text),None)
            if (prop.get("role")=="assistant" and not prop.get("tool") and user.get("role")=="user" and bound and
                    re.search(VERB[op],text,re.I) and re.search(r"\b(?:confirm|proceed|go ahead|would you like)\b",text,re.I)):
                if ASSENT.search(reply) and not QUALIFIER.search(reply):
                    add(confirmation,"proposal_response","explicit_assent_wording",[prop["id"],user["id"]],{"proposal_bound_object_or_item":bound,"assent_span":ASSENT.search(reply).group().strip()})
                elif CHANGE.search(reply):
                    variants=[str(x) for x in args.get("new_item_ids",[])]+([str(args["payment_method_id"])] if args.get("payment_method_id") else [])
                    changed=next((v for v in variants if v and v in reply and v not in text),None)
                    if changed:
                        add(confirmation,"proposal_response","revised_concrete_parameter",[prop["id"],user["id"]],
                            {"proposal_bound_object_or_item":bound,"parameter_in_reply_and_call":changed})
        if i+2<len(events) and payments:
            post=events[i+2]
            if post.get("role")=="assistant" and not post.get("tool"):
                for clause in re.split(r"(?<=[.!?])\s+|\n",post.get("text","")):
                    match=RESTRICTION.search(clause)
                    if not match or "?" in clause or not MONEY.search(clause):continue
                    scope="original" if "original" in match.group().lower() else next((t for t in ("gift card","credit card","paypal") if t in match.group().lower()),None)
                    if scope:
                        add(payrule,"customer_restrictive_wording",scope,[post["id"]],{"quoted_span":match.group(),"payment_records":[x[0] for x in payments],"unadjudicated":True})
    # chronological evidence IDs in stable source order, including call/result.
    order={e["id"]:i for i,e in enumerate(events)}
    for u in units:u["event_ids"].sort(key=order.__getitem__)
    return units


def features(units):
    return {(u["operation"],u["policy_id"],u["facet"],u["value"]) for u in units}


def alignment(units):
    groups=defaultdict(set)
    for u in units:groups[u["object_id"],u["operation"],u["policy_id"],u["facet"]].add(u["value"])
    return groups


def select(by_id,baseline):
    baseline=tuple(sorted(baseline))
    pairs=[]
    for a,b in combinations(sorted(by_id),2):
        x,y=features(by_id[a]),features(by_id[b])
        ax,ay=alignment(by_id[a]),alignment(by_id[b])
        contrasts=[k for k in sorted(ax.keys() & ay.keys()) if ax[k].isdisjoint(ay[k])]
        score=(len(contrasts),len(x|y))
        pairs.append({"ids":(a,b),"score":score,"two_sided":bool(x-y and y-x),"matched_distinct_observations":contrasts})
    base=next(p for p in pairs if p["ids"]==baseline)
    eligible=[p for p in pairs if p["two_sided"]]
    better=[p for p in eligible if p["score"]>base["score"]]
    if better:
        strongest=max(p["score"] for p in better)
        best=next(p for p in better if p["score"]==strongest)
        return list(best["ids"]),"strict_complementary_gain",pairs
    return list(baseline),("no_two_sided_grounded_difference" if not eligible else "no_strict_gain_over_coverage"),pairs
