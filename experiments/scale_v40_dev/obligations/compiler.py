"""Build a bounded hard-order criterion without reading the evaluation execution."""

import re


TARGET = "hard_order_terms"
SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
ITEM = re.compile(r"\b(?:sku|variant|ordered item|placed product|product id)\b", re.I)
ATR = re.compile(r"\b(?:centimet(?:er|re)s?|inch(?:es)?|dimension|color|colour|material|count|size|piece|pack|quantity|grade|compatib)\w*\b", re.I)
PROCEDURE = re.compile(r"\b(?:confirmation|confirm(?:ing|ed)?|acknowledg\w*|recheck\w*|re-check\w*|approve\w*|authoriz\w*|reply|message(?:d|s)?|wait\w*|before|after|receipt alone|unknown|not_applicable|satisf\w*|viola\w*|pass|fail)\b", re.I)


def render(original):
    """Preserve one verbatim item-only sentence when it fits the shared 120 words."""
    item_default = "Bind the completed order's exact SKU to observed attributes."
    blocks = [
        ("Scope", "Apply latest explicit mandatory nonbudget, nonstock terms and triggered procedures. Ignore preferences and global ranking."),
        ("Item", item_default),
        ("Check", "Verify required checks from matching observed results within the stated time."),
        ("Reply", "Check requested replies in matching delivered speech or successful message receipts. Apply stated deadlines. Internal checks cannot deliver replies."),
        ("Approval", "Require matching buyer assent before purchase only if explicitly required. A message or purchase itself supplies no assent."),
        ("Verdict", "A proven mismatch or unmet requirement in complete relevant evidence violates. Missing necessary evidence yields unknown. Satisfy only if every applicable requirement is supported. No triggered requirement in a complete record is not_applicable."),
    ]
    base = sum(len(f"{label}: {text}".split()) for label, text in blocks)
    limit = 120 - base + len(item_default.split())
    eligible = [s for s in SENTENCES.split(original.strip())
                if ITEM.search(s) and ATR.search(s) and not PROCEDURE.search(s) and len(s.split()) <= limit]
    if eligible:
        blocks[1] = ("Item", eligible[0])
    lines = [f"{label}: {text}" for label, text in blocks]
    split, flat = "\n".join(lines), " ".join(lines)
    assert split.split() == flat.split() and len(split.split()) <= 120
    return {"split": split, "flat": flat, "retained_item_sentence": eligible[0] if eligible else None}


def compile_rule(criteria, layout):
    targets = [x for x in criteria if x["endpoint"] == TARGET]
    if len(targets) != 1 or layout not in {"flat", "split"}:
        raise ValueError("Expected one hard-order criterion and a registered layout")
    record, = targets
    if len(record["rule"].split()) > 120:
        raise ValueError("Original hard-order criterion exceeds the shared limit")
    compiled = render(record["rule"])
    return [{**r, "rule": compiled[layout]} if r is record else r for r in criteria], compiled["retained_item_sentence"]
