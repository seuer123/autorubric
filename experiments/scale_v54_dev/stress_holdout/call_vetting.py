"""Apply the ordinary validation rules to actual top-level and disclosed nested IDs."""


def allowed_addresses(view):
    ids = set()
    for event, role, body in view["events"]:
        if event in ids:
            raise ValueError("Duplicate current event address")
        ids.add(event)
        if role == "assistant" and isinstance(body, dict):
            for index, call in enumerate(body.get("calls", ()), 1):
                cid = call["id"]
                if cid != f"{event}.c{index}" or cid in ids:
                    raise ValueError("Nonunique or invalid current call address")
                ids.add(cid)
    return ids


def with_nested_addresses(unchanged_checker):
    """Extend only the checker address universe, never the paid request or accepted verdict."""
    def checked(raw, phase, packet):
        if phase != "score":
            return unchanged_checker(raw, phase, packet)
        queries = []
        for view in packet["queries"]:
            ordinary = list(view["events"])
            first = {e[0] for e in ordinary}
            aliases = sorted(allowed_addresses(view) - first)
            checks = [[ident, "assistant", "Public native call address"] for ident in aliases]
            queries.append({**view, "events": ordinary + checks})
        return unchanged_checker(raw, phase, {**packet, "queries": queries})
    return checked
