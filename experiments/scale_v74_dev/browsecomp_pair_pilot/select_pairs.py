"""Select two Support trajectories using visible local retrieval receipts only."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import re
import unicodedata


SLOTS = ("S1", "S2", "S3")
PAIRS = tuple(combinations(SLOTS, 2))
TOOLS = {"search", "visit"}
DOC_ID = r"[A-Za-z0-9_.:-]{1,96}"
SEARCH_BEGIN = re.compile(r"\AA local corpus search for ")
LOCAL_RESULTS = re.compile(r"(?m)^## Local Results[ \t]*$")
SEARCH_BLOCK = re.compile(
    rf"(?m)^[ \t]*[1-5]\. (?:Document ID|Doc ID|Docid):[ \t]*({DOC_ID})[ \t]*\r?\n"
    r"Score:[ \t]*-?\d+(?:\.\d+)?[ \t]*\r?\nSnippet:[ \t]*"
)
VISIT_BEGIN = re.compile(rf"\ASuccessfully visited the docid ({DOC_ID})\.\r?\n")
CLAUSE_BREAK = re.compile(
    r"(?<=[!?])\s+|(?<=\w\w\.)\s+|[;,](?:\s+|$)|\r?\n+|"
    r"\s+(?:and|but)\s+(?=(?:also |then )?(?:"
    r"was|were|is|has|have|had|died|served|met|became|released|"
    r"passed|worked|published|won|we|the|they|he|she|it|its|whose)\b)",
    re.I,
)
WORD = re.compile(r"[^\W\d_]+|\d+(?:\.\d+)?")
YEAR = r"[12]\d{3}"
YEAR_RANGE = re.compile(rf"\b(?:between|from) ({YEAR}) (?:and|to|through) ({YEAR})\b")
YEAR_BOUND = re.compile(rf"\b(before|after) ({YEAR})\b")
DECADE = re.compile(r"(?<!\d)([12]\d{2}0)s\b")
SHORT_DECADE = re.compile(r"(?<!\d)([1-9]0)s\b")
NEGATIVE = re.compile(r"\b(?:never|without|neither|no|not)\b")
QUOTED = re.compile(r'["“]([^"”\n]{3,96})["”]')
META = re.compile(r"(?im)^(?:---|url:.*|published time:.*|category:.*|author:.*|date:.*)$")
STOP = set(
    """a an and are as at be been being but by can could did do does during
    each for from had has have he her here him his how i in into is it its
    me more most my of on one or other our out over said she should so some
    than that the their them then there these they this those to under upon
    us use used was we were what when where which while who whom whose
    will with within would you your several same also based provide identify
    name known between before after inclusive about including particular
    please named called following above mentioned certain""".split()
)


def _digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def _normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _term(word):
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _tokens(text):
    return [_term(word) for word in WORD.findall(text) if word not in STOP]


def _condition(clause):
    phrases = tuple(" ".join(WORD.findall(quote)) for quote in QUOTED.findall(clause))
    numeric_limits = []
    for pattern in (YEAR_RANGE, YEAR_BOUND, DECADE):
        for match in pattern.finditer(clause):
            if pattern == YEAR_RANGE:
                numeric_limits.append((int(match[1]), int(match[2])))
            elif pattern == DECADE:
                numeric_limits.append((int(match[1]), int(match[1]) + 9))
            else:
                year = int(match[2])
                numeric_limits.append((0, year - 1) if match[1] == "before" else (year + 1, 2999))
        clause = pattern.sub(" ", clause)
    short_decades = tuple(int(match[1]) for match in SHORT_DECADE.finditer(clause))
    clause = SHORT_DECADE.sub(" ", clause)
    tokens = _tokens(clause)
    numbers = {term for term in tokens if term[0].isdigit()}
    terms = tuple(dict.fromkeys(term for term in tokens if term not in numbers))
    if len(terms) < 2:
        return None
    return terms, numbers, tuple(numeric_limits), short_decades, phrases, bool(NEGATIVE.search(clause))


def _conditions(question):
    clauses = CLAUSE_BREAK.split(unicodedata.normalize("NFKC", question).casefold())
    conditions = []
    for clause in clauses:
        condition = _condition(clause)
        if condition is not None and condition not in conditions:
            conditions.append(condition)
    return conditions


def _fragments(text):
    if isinstance(text, str):
        return text, ""
    if isinstance(text, dict):
        return text.get("head", ""), text.get("tail", "")
    return "", ""


def _receipt_documents(tool, text, call):
    head, tail = _fragments(text)
    if tool == "visit":
        match = VISIT_BEGIN.match(head)
        if match and call.get("arguments", {}).get("docid") == match[1]:
            yield match[1], head[match.end():]
            if tail:
                yield match[1], tail
        return
    marker = LOCAL_RESULTS.search(head)
    if not (SEARCH_BEGIN.match(head) and marker):
        return
    # A clipped tail can start in the middle of a snippet. Use it only after a new result header.
    for fragment in (head[marker.end():], tail):
        blocks = list(SEARCH_BLOCK.finditer(fragment))
        for index, block in enumerate(blocks):
            end = blocks[index + 1].start() if index + 1 < len(blocks) else len(fragment)
            yield block[1], fragment[block.end():end]


def _evidence_windows(body):
    body = META.sub("", body)
    sentences = re.split(r"(?<=[.!?])\s+|\n{2,}", body)
    for index, sentence in enumerate(sentences):
        # Local windows allow a title or one adjoining sentence to establish scope.
        adjacent = sentences[index + 1:index + 2]
        for text in (sentence, " ".join((sentence, *adjacent))):
            words = WORD.findall(_normalized(text))
            for start in range(0, len(words), 26):
                window = words[start:start + 48]
                if len(window) >= 8 and sum(word.isalpha() for word in window) >= 6:
                    yield " ".join(window), set(_term(word) for word in window)


def _matching_conditions(conditions, frequencies, window, terms):
    years = {int(year) for year in terms if len(year) == 4 and year.isdecimal() and year[0] in "12"}
    decade_remainders = {year % 100 // 10 for year in years}
    padded_window = f" {window} "
    for index, (wanted, numbers, limits, decades, quotes, negated) in enumerate(conditions):
        overlap = terms.intersection(wanted)
        middle = len(wanted) // 2
        distinctive = {term for term in overlap if frequencies[term] <= 2}
        if (
            len(overlap) >= min(3, len(wanted))
            and len(overlap) * 2 >= len(wanted)
            and (distinctive or len(overlap) == len(wanted))
            and terms.intersection(wanted[:middle])
            and terms.intersection(wanted[middle:])
            and numbers <= terms
            and all(any(low <= year <= high for year in years) for low, high in limits)
            and all(decade // 10 in decade_remainders or f" {decade} s " in padded_window for decade in decades)
            and all(f" {quote} " in padded_window for quote in quotes if quote)
            and (not negated or NEGATIVE.search(window))
        ):
            yield index


def _track_features(packet, conditions, frequencies):
    calls = defaultdict(list)
    receipts = Counter()
    events = packet["events"]
    positions = [event["pos"] for event in events]
    if any(type(pos) is not int or pos < 0 for pos in positions) or len(set(positions)) != len(positions):
        raise ValueError("Support event positions must be unique nonnegative integers")
    for event in events:
        if event["surface"] == "archived_assistant_with_calls":
            for call in event.get("calls", []):
                if call.get("id"):
                    calls[call["id"]].append((event["pos"], call))
        if event["surface"] == "archived_tool_receipt" and event.get("receipt_id"):
            receipts[event["receipt_id"]] += 1

    docs = set()
    direct = set()
    hits = defaultdict(dict)
    bound_count = 0
    substantive_count = 0
    for event in sorted(events, key=lambda event: event["pos"]):
        tool = event.get("tool_name")
        if event["surface"] != "archived_tool_receipt" or tool not in TOOLS:
            continue
        receipt = event.get("receipt_id")
        matches = calls.get(receipt, [])
        if len(matches) != 1 or receipts[receipt] != 1:
            continue
        call_pos, call = matches[0]
        pos = event["pos"]
        if call_pos >= pos or call["name"] != tool:
            continue
        bound_count += 1
        substantive = False
        for doc_id, body in _receipt_documents(tool, event.get("text"), call):
            doc = _digest("browsecomp-public-doc\0" + doc_id)
            for window, terms in _evidence_windows(body):
                substantive = True
                docs.add(doc)
                if tool == "visit":
                    direct.add(doc)
                for condition in _matching_conditions(conditions, frequencies, window, terms):
                    prior = hits[condition].get(doc)
                    if prior is None or (tool == "visit" and prior["tool"] == "search"):
                        hits[condition][doc] = {"receipt_pos": pos, "tool": tool}
        substantive_count += int(substantive)
    return docs, direct, hits, bound_count, substantive_count


def select_pairs(question: str, tracks: dict, task_alias: str) -> dict:
    """Return deterministic Support pairs and review anchors.

    The indexed matches are lexical retrieval clues, without a claim that
    the receipt proves an answer, veracity or identity across documents.
    """
    if not isinstance(question, str) or not question.strip() or not isinstance(task_alias, str) or not task_alias:
        raise ValueError("A task alias and nonempty Support question are required")
    if set(tracks) != set(SLOTS):
        raise ValueError("Exactly the three registered Support slots are required")
    for slot, packet in tracks.items():
        if packet.get("question", question) != question or packet.get("slot", slot) != slot:
            raise ValueError("Support question or role differs from the selected task")
    conditions = _conditions(question)
    frequencies = Counter(term for terms, *_ in conditions for term in terms)
    features = {slot: _track_features(tracks[slot], conditions, frequencies) for slot in SLOTS}
    pair_scores = {}
    for pair in PAIRS:
        left, right = (features[slot] for slot in pair)
        docs_a, direct_a, hits_a, *_ = left
        docs_b, direct_b, hits_b, *_ = right
        both_conditions = set(hits_a) | set(hits_b)
        visited_conditions = {
            index for hits in (hits_a, hits_b) for index, routes in hits.items()
            if any(route["tool"] == "visit" for route in routes.values())
        }
        pair_scores[pair] = {
            "substantive_documents": len(docs_a | docs_b),
            "visited_documents": len(direct_a | direct_b),
            "balanced_document_contribution": min(len(docs_a - docs_b), len(docs_b - docs_a)),
            "overlapping_documents": len(docs_a & docs_b),
            "conditions": sorted(both_conditions),
            "visited_conditions": sorted(visited_conditions),
            "balanced_condition_contribution": min(len(set(hits_a) - set(hits_b)), len(set(hits_b) - set(hits_a))),
        }
    def coverage_rank(pair):
        score = pair_scores[pair]
        return score["substantive_documents"], score["visited_documents"], score["balanced_document_contribution"]

    coverage = max(PAIRS, key=coverage_rank)
    baseline = pair_scores[coverage]
    candidate = coverage
    candidate_rank = None
    for pair, score in pair_scores.items():
        gained = sorted(set(score["conditions"]) - set(baseline["conditions"]))
        lost = sorted(set(baseline["conditions"]) - set(score["conditions"]))
        lost_visited = sorted(set(baseline["visited_conditions"]) - set(score["visited_conditions"]))
        keeps_document_coverage = score["substantive_documents"] * 4 >= baseline["substantive_documents"] * 3
        score["contrast"] = {
            "added_conditions": gained,
            "lost_conditions": lost,
            "lost_visited_conditions": lost_visited,
            "document_delta": score["substantive_documents"] - baseline["substantive_documents"],
            "visited_document_delta": score["visited_documents"] - baseline["visited_documents"],
            "keeps_document_coverage": keeps_document_coverage,
        }
        if gained and not lost and not lost_visited and keeps_document_coverage:
            rank = (
                len(score["conditions"]), len(score["visited_conditions"]),
                score["balanced_condition_contribution"], *coverage_rank(pair),
            )
            if candidate_rank is None or rank > candidate_rank:
                candidate, candidate_rank = pair, rank
    return {
        "random": list(PAIRS[int(_digest("browsecomp-pair-random-v1\0" + task_alias), 16) % len(PAIRS)]),
        "coverage": list(coverage),
        "candidate": list(candidate),
        "features": {
            slot: {
                "bound_receipts": bound,
                "substantive_receipts": substantive,
                "document_hashes": sorted(docs),
                "visited_document_hashes": sorted(direct),
                "condition_indexes": sorted(hits),
            }
            for slot, (docs, direct, hits, bound, substantive) in features.items()
        },
        "pair_scores": {"+".join(pair): score for pair, score in pair_scores.items()},
        "condition_count": len(conditions),
        "candidate_claims": [
            {"slot": slot, "condition_index": index, "document_sha256": doc, **route}
            for slot in candidate for index, routes in sorted(features[slot][2].items())
            for doc, route in sorted(routes.items())
        ],
    }
