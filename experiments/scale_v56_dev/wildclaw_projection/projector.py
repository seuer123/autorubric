"""Byte-bounded projection of v55 visible events. No network, shell, score, or task-specific rules."""
from collections import defaultdict
import json
import re


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def wire_bytes(packet):
    return len(canonical(packet))


# Public file references from delivered user text, shared across tasks and both roles.
FILENAME = re.compile(rb"(?<![\w.-])([\w.-]{1,100}\.[a-zA-Z][a-zA-Z0-9]{1,7})(?![\w.-])")
OUTPUT_LOCATION = re.compile(rb"(?:^|[/\\\s])(?:results?|outputs?|deliverables?)[/\\]", re.I)


def merged(raw, spans):
    """Inward-round split UTF-8 code points; adjacent original ranges can be joined exactly."""
    valid = []
    for lo, hi in sorted(spans):
        lo, hi = max(0, lo), min(len(raw), hi)
        while lo < hi and raw[lo] & 192 == 128:
            lo += 1
        while hi > lo and hi < len(raw) and raw[hi] & 192 == 128:
            hi -= 1
        if hi <= lo:
            continue
        if valid and lo <= valid[-1][1]:
            valid[-1] = (valid[-1][0], max(hi, valid[-1][1]))
        else:
            valid.append((lo, hi))
    return valid


def omitted_ranges(events, selected):
    groups = []
    for ix, row in enumerate(events):
        if ix not in selected:
            pos = row["pos"]
            if groups and groups[-1][1] == pos - 1:
                groups[-1][1] = pos
            else:
                groups.append([pos, pos])
    return groups


class Projection:
    def __init__(self, source, budget):
        self.events = []
        self.fields = []
        self.raw = {}
        self.slots = {}
        self.spans = {}
        self.budget = budget
        for ix, event in enumerate(source):
            if event["pos"] != ix + 1 or event["role"] not in {"user", "assistant", "toolResult"}:
                raise ValueError("Expected ordered, one-based v55 public events")
            row = {k: event[k] for k in ("pos", "id", "role", "tool", "link", "is_error")}
            row["calls"] = [{"id": c["id"], "name": c["name"]} for c in event["calls"]]
            self.events.append(row)
            self.fields.append([])
            def field(parent, name, raw):
                key = (ix, len(self.fields[ix]))
                self.fields[ix].append(key)
                self.raw[key] = raw
                datum = {"source_bytes": len(raw), "parts": []}
                parent[name] = self.slots[key] = datum
                self.spans[key] = []
            field(row, "text", event["text"].encode("utf-8"))
            for store, call in zip(row["calls"], event["calls"]):
                field(store, "arguments", canonical(call["arguments"]))
        self.event_sizes = [wire_bytes(row) for row in self.events]
        self.selected = set()
        self.missing = omitted_ranges(self.events, self.selected)
        self.kept = 0
        self.total = sum(map(len, self.raw.values()))
        self.occupied = 0
        if self.size() > budget:
            raise ValueError("Budget cannot encode the empty projection and explicit losses")

    def packet(self, materialize):
        return {"events": [self.events[i] for i in sorted(self.selected)] if materialize else [],
                "omitted_event_ranges": self.missing,
                "stats": {"source_events": len(self.events), "retained_events": len(self.selected),
                          "source_content_bytes": self.total, "retained_content_bytes": self.kept,
                          "omitted_content_bytes": self.total-self.kept}}

    def size(self):
        return wire_bytes(self.packet(False)) + self.occupied + max(0, len(self.selected)-1)

    def include(self, group):
        new = set(group) - self.selected
        if not new:
            return True
        old_missing = self.missing
        cost = sum(self.event_sizes[i] for i in new)
        self.selected.update(new)
        self.occupied += cost
        self.missing = omitted_ranges(self.events, self.selected)
        if self.size() <= self.budget:
            return True
        self.selected.difference_update(new)
        self.occupied -= cost
        self.missing = old_missing
        return False

    def extend(self, key, intervals):
        assert key[0] in self.selected
        raw = self.raw[key]
        prev = self.spans[key]
        new = merged(raw, prev + intervals)
        if new == prev:
            return True
        oldparts = self.slots[key]["parts"]
        parts = [[lo, hi, raw[lo:hi].decode("utf-8")] for lo, hi in new]
        wire_delta = wire_bytes(parts)-wire_bytes(oldparts)
        byte_delta = sum(hi-lo for lo,hi in new) - sum(hi-lo for lo,hi in prev)
        self.occupied += wire_delta
        self.kept += byte_delta
        if self.size() <= self.budget:
            self.spans[key] = new
            self.slots[key]["parts"] = parts
            return True
        self.occupied -= wire_delta
        self.kept -= byte_delta
        return False

    def fill_prefix(self, key):
        # First try full: merging adjacent spans can make a complete field cheaper.
        n = len(self.raw[key])
        if self.extend(key, [(0,n)]):
            return True
        lo, hi = 0, min(n, self.budget+sum(b-a for a,b in self.spans[key]))
        while lo+1 < hi:
            mid = (lo+hi)//2
            if self.extend(key, [(0,mid)]):
                lo = mid
            else:
                hi = mid
        return False


def ordered_groups(source, proj):
    # Bind only unambiguous prior call IDs with the same returned tool name.
    calls, receipts = defaultdict(list), defaultdict(list)
    for i, e in enumerate(source):
        for c in e["calls"]:
            calls[c["id"]].append((i,c["name"]))
        if e["role"] == "toolResult":
            receipts[e["link"]].append((i,e["tool"]))
    owners = list(range(len(source)))
    for k, found in calls.items():
        returned = receipts.get(k, [])
        if k and len(found)==len(returned)==1:
            (i,a),(j,b) = found[0], returned[0]
            if i<j and a==b:
                owners[j]=i
    groups = defaultdict(list)
    for ix, owner in enumerate(owners):
        groups[owner].append(ix)
    needles = set()
    for i,e in enumerate(source):
        if e["role"]=="user":
            needles.update(x.lower() for x in FILENAME.findall(proj.raw[(i,0)]))
    pattern = re.compile(b"|".join(re.escape(x) for x in sorted(needles))) if needles else None
    hits = {}
    for key, raw in proj.raw.items():
        # Store first and last matching byte position only. Content stays in original order.
        first = last = None
        if pattern:
            lower = raw.lower()
            for match in pattern.finditer(lower):
                if first is None:
                    first=match.start()
                last=match.start()
        if first is None:
            match = OUTPUT_LOCATION.search(raw)
            if match:
                first=last=match.start()
        hits[key] = [] if first is None else sorted({first,last})
    last_speech = max((i for i,e in enumerate(source) if e["role"]=="assistant" and e["text"].strip()),default=-1)
    def importance(members):
        relevant = any(hits[k] for i in members if source[i]['role']!='user' for k in proj.fields[i])
        return (not any(source[i]["role"]=="user" for i in members),last_speech not in members,
                not relevant, min(min(members),len(source)-max(members)-1), min(members))
    return sorted(groups.values(), key=importance), hits


def project(events, budget, mode="mixed"):
    """Project under compact JSON UTF-8 wire bytes. Mode is deliberately absent from model input.

    Event.text uses its original UTF-8 string. Call.arguments uses canonical JSON UTF-8.
    Every part is [inclusive source byte start, exclusive source byte end, verbatim text].
    The complement within source_bytes is omitted. omitted_event_ranges are inclusive positions.
    """
    if mode not in ("mixed","prefix") or isinstance(budget,bool) or not isinstance(budget,int) or budget < 0:
        raise ValueError("Expected a nonnegative integer byte cap and mixed or prefix mode")
    p = Projection(events,budget)
    if mode=="prefix":
        stop = False
        for i in range(len(events)):
            if not p.include([i]):
                break
            for key in p.fields[i]:
                if not p.fill_prefix(key):
                    stop = True
                    break
            if stop:
                break
    else:
        groups, hits = ordered_groups(events,p)
        for group in groups:
            p.include(group)
        groups = [g for g in groups if g[0] in p.selected]
        keys = [k for g in groups for i in g for k in p.fields[i] if p.raw[k]]
        # First preserve early/late contents on both sides of linked calls. Small fields close at once.
        for key in keys:
            n=len(p.raw[key])
            p.extend(key, [(0,144),(n-144,n)])
        # Retain literal user-named file / generic output-path neighborhoods before larger fills.
        for key in keys:
            p.extend(key, [(h-96,h+224) for h in hits[key]])
        # Prefer whole call/receipt groups; only complete groups that fit the current envelope.
        # Upper-bound extra JSON quoting conservatively with the actual complete wire delta.
        for g in groups:
            fields=[k for i in g for k in p.fields[i] if p.raw[k]]
            extra=0
            for k in fields:
                n=len(p.raw[k])
                if p.spans[k] != [(0,n)]:
                    extra+=wire_bytes([[0,n,p.raw[k].decode()]])-wire_bytes(p.slots[k]["parts"])
            if p.size()+extra+32 <= budget:
                for k in fields:
                    p.extend(k,[(0,len(p.raw[k]))])
        # Progressive caps preserve context on both ends before any long field can monopolize the rest.
        for width in (512,1536,4096,12288):
            for key in keys:
                n=len(p.raw[key])
                p.extend(key,[(0,width),(n-width,n)])
        for key in keys:
            if p.size()+8 > budget:
                break
            p.fill_prefix(key)
    result = p.packet(True)
    if wire_bytes(result) != p.size() or p.size() > budget:
        raise AssertionError("Wire-size accounting mismatch")
    return result
