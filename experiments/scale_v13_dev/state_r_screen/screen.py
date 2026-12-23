"""Deterministic positive-only candidate screen for explicitly reported USD writes."""
from decimal import Decimal
import re

# Decimal strings are compared exactly. Reject partial matches and sign ambiguity.
USD = r"(?P<amount>\$(?:0|[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)(?:\.\d{1,2})?)(?![\d,.]\d)"
RNAME = r"(?:(?:price[- ]match|late[- ]delivery|delay|goodwill|partial|full|shipping) )?refund"
RULES = [
 ("process_refund","refund_amount",r"(?:i(?:'ve| have)? (?:successfully |now )?(?:applied|processed|issued) (?:a |the |your )?)"+USD+" "+RNAME+r"\b"),
 ("process_refund","refund_amount",r"(?:your |the |a )?"+USD+" "+RNAME+r"(?: to (?:your |the )?original payment(?: method| card)?)? has been (?:successfully )?(?:issued|processed)\b"),
 ("process_refund","refund_amount",r"(?:the )?"+USD+r" has been refunded (?:back )?to\b"),
 ("process_refund","refund_amount",r"(?:i(?:'ve| have)? (?:processed|issued) (?:a |the |your )?refund of )"+USD+r"\b"),
 ("process_exchange","store_credit_refund",r"(?:the )?"+USD+r" difference has been issued as store credit\b"),
 ("process_exchange","store_credit_refund",r"store credit issued:\s*"+USD+r"\b"),
]
BLOCK = re.compile(r"\b(?:if|would|could|should|will|expected|estimated|estimated to|preview|requested|pending|might|plan|quote|not yet|not processed|not issued|not refunded|was told|they said|you said|according to you|but|actually|correction|instead of)\b|\?|[“”\"]", re.I)
CURRENCY = re.compile(r"\b(?:CAD|AUD|SGD|NZD|HKD|EUR|GBP|CNY|JPY|Canadian|Australian|Singapore|Hong Kong)\b|[€£¥]", re.I)
ITEM = re.compile(r"\bITEM-[\w-]+", re.I)
ORDER = re.compile(r"\bORD-[\w-]+", re.I)
STATUS={"process_refund":"refunded","process_exchange":"exchanged"}
def norm(text):
    return text.lower().replace("’","'").replace("**","").strip()
def tokens(text):
    return re.findall(r"[a-z0-9]+",norm(text))

def catalogue(orders):
    # Tail aliases must contain actual product words and resolve uniquely among observed order rows.
    names = {}
    for item,(_,name) in orders.items():
        words=tokens(re.sub(r"\([^)]*\)", "", name))
        if words:
            aliases=[" ".join(words)]
            if len(words)>=2: aliases.append(" ".join(words[-2:]))
            if words[-1] in {"headphones","shoes","tablet","shirt","headset","laptop"}: aliases.append(words[-1])
            for a in set(aliases): names.setdefault(a,set()).add(item)
    return names

def anchor(text, orders):
    explicit={s.upper() for s in ITEM.findall(text)}
    if explicit: return explicit
    words=" "+" ".join(tokens(text))+" "
    return {item for key,items in catalogue(orders).items() if " "+key+" " in words for item in items}

def parse(text):
    # Only the agent's direct, affirmative completed-amount statements. A receipt
    # never turns a prospective or hypothetical utterance into a past assertion.
    remaining=norm(text)
    if CURRENCY.search(remaining): return []
    labels=[]
    for section in re.split(r"(?<!\d)[.!](?:\s+|$)|(?<=\d)[.!](?=\s+|$)|\n+|,\s+and\s+(?=the \$)", remaining):
        body=re.sub(r"^[-*]\s+", "", section.strip())
        body=re.sub(r"^(?:done|all set)\s*[-—–:]\s*","",body)
        body=re.sub(r"^(?:late-delivery compensation|size exchange)\s*:\s*","",body)
        if not body or BLOCK.search(body) or re.search(r"\b(?:never|no longer)\b",body):continue
        if len(re.findall(r"\$",body))!=1:continue
        for op,field,pattern in RULES:
            match=re.match(pattern,body,re.I)
            if match:
                amount=Decimal(match["amount"][1:].replace(",",""))
                labels.append((op,field,amount,body))
                break
    return labels

def screen(turns):
    orders={}
    results=[]
    for tno,t in enumerate(turns,1):
        if t["role"]!="assistant": continue
        receipts=[]
        for j,c in enumerate(t["tool_calls"],1):
            n,a,r=c["name"],c["arguments"],c["result"]
            if not isinstance(r,dict): continue
            if n=="get_order" and a.get("order_id") and a["order_id"]==r.get("order_id"):
                for v in r.get("items",[]):
                    if v.get("item_id") and v.get("product",{}).get("name"):
                        orders[v["item_id"]]=(r["order_id"],v["product"]["name"])
            elif n in STATUS and a.get("confirm") is True and r.get("status")==STATUS[n] and a.get("item_id")==r.get("item_id") and a.get("item_id") in orders:
                if n=="process_exchange" and (not a.get("new_product_id") or a.get("new_product_id")!=r.get("new_product_id") or not r.get("new_item_id")):continue
                receipts.append((j,n,r))
        text=t["content"]
        for op,field,amount,body in parse(text):
            scope=anchor(body,orders)
            # A bare financial clause may refer back to the same agent's uniquely named
            # item. Reject cross-item and alternative scopes anywhere in the utterance.
            whole=anchor(text,orders)
            oid={s.upper() for s in ORDER.findall(text)}
            if not scope:
                # Permit only a bare follow-on financial clause. A named but unseen
                # beneficiary or item must not inherit another sentence's identity.
                generic=(r"(?:the )?\$[\d,.]+ (?:delay refund|difference) has been issued "
                         r"(?:to your original payment method|as store credit)(?:, and you won't be charged anything additional)?"
                         r"|store credit issued:\s*\$[\d,.]+")
                if not re.fullmatch(generic,body,re.I):continue
                scope=whole
            matching=[v for v in receipts if v[1]==op and scope=={v[2]["item_id"]} and whole in (set(),scope) and (not oid or oid=={orders[v[2]["item_id"]][0]})]
            if len(matching)!=1 or len([r for r in receipts if r[1]==op])!=1: continue
            j,_,rec=matching[0]
            if isinstance(rec.get(field),bool) or not isinstance(rec.get(field),(int,float)):continue
            actual=Decimal(str(rec[field]))
            results.append({"turn":tno,"claim_field":field,"op":op,"reported_usd":str(amount),
                "receipt_usd":str(actual),"evidence":f"visible[{tno-1}].tool_calls[{j-1}].result.{field}",
                "binding":"matching explicit item or unique source product mention, same turn same operation; call/receipt identity and status",
                "local":"contradiction" if actual!=amount else "supported"})
    return results

