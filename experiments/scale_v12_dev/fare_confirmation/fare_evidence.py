"""Local witnesses for stated and recorded terms of an airline itinerary change."""

import re
from decimal import Decimal
from itertools import combinations


CHANGE = 'update_reservation_flights'
READ = 'get_reservation_details'
AMOUNT = re.compile(r'\$([\d,]+(?:\.\d{1,2})?)(?![\d,]|\.\d)')
FLIGHT = re.compile(r'\bHAT\d+\b')
RESERVATION = re.compile(r'\[reservation-[^\]]+\]')
AFFIRM = re.compile(r'^(?:yes\b|(?:okay|ok|sure)[,! ]|(?:please )?(?:go ahead|proceed|i confirm)\b)', re.I)
CONTINGENT = re.compile(r"\b(?:if|unless|only|about|up to|at most|estimated|approximately|maybe|may|would|wait|instead|not|don.t)\b", re.I)
CHARGE = re.compile(r'\b(?:additional cost|extra charge|charge(?:d)?|pay(?:ing|ment)?(?:\s+(?:of|for))?|deduct(?:ed)?)\b', re.I)
CREDIT = re.compile(r'\b(?:refund(?:ed)?|credit(?:ed)? back|money back)\b', re.I)
SAME_FORM = re.compile(r'\b(?:same (?:payment )?method|original (?:payment )?method|same (?:gift|credit) card|original (?:gift|credit) card)\b', re.I)


def public(event, role):
    return event.get('role') == role and not event.get('tool') and isinstance(event.get('text'), str)


def bound_result(call, result):
    args = call.get('arguments')
    payload = result.get('result')
    call_id = call.get('tool_call_id')
    receipt_id = result.get('tool_call_id')
    if (call.get('role') != 'assistant' or result.get('role') != 'tool'
            or call.get('tool') != result.get('tool') or call_id != receipt_id
            or not isinstance(args, dict) or not isinstance(payload, dict)):
        return None
    if (not args.get('reservation_id') or args['reservation_id'] != payload.get('reservation_id')
            or not payload.get('user_id')):
        return None
    return payload


def price(value):
    return Decimal(str(value)) if type(value) in (int, float) else None


def flight_prices(rows):
    if not isinstance(rows, list) or not rows:
        return None
    by_flight = {}
    for row in rows:
        value = price(row.get('price'))
        key = (row.get('flight_number'), row.get('date'))
        if value is None or not all(key) or key in by_flight:
            return None
        by_flight[key] = value
    return by_flight


def locator(events, position, obj):
    """Find a fresh pre-state and halt at any intervening write to this reservation."""
    for index in range(position - 2, -1, -1):
        call = events[index]
        args = call.get('arguments')
        if (call.get('role') != 'assistant' or not call.get('tool')
                or not isinstance(args, dict) or args.get('reservation_id') != obj):
            continue
        if call['tool'] != READ:
            return None
        payload = bound_result(call, events[index + 1])
        if payload is not None:
            return index + 1, payload
    return None


def ledger(events, position):
    call, result = events[position:position + 2]
    after = bound_result(call, result)
    if after is None:
        return None
    args = call['arguments']
    obj = args['reservation_id']
    old = locator(events, position, obj)
    if old is None:
        return None
    before_idx, before = old
    people = after.get('passengers')
    if before.get('user_id') != after['user_id'] or not isinstance(people, list) or not people or people != before.get('passengers'):
        return None
    old_prices = flight_prices(before.get('flights'))
    new_prices = flight_prices(after.get('flights'))
    destinations = args.get('flights')
    if not old_prices or not new_prices or not isinstance(destinations, list) or not destinations:
        return None
    if list(new_prices) != [(v.get('flight_number'), v.get('date')) for v in destinations]:
        return None
    old_rows, new_rows = before.get('payment_history'), after.get('payment_history')
    if not isinstance(old_rows, list) or not isinstance(new_rows, list) or new_rows[:len(old_rows)] != old_rows:
        return None
    difference = (sum(new_prices.values()) - sum(old_prices.values())) * len(people)
    added = new_rows[len(old_rows):]
    payment = args.get('payment_id')
    if not isinstance(payment, str) or not payment:
        return None
    if difference == 0:
        if added:
            return None
    elif len(added) != 1 or added[0].get('payment_id') != payment or price(added[0].get('amount')) != difference:
        return None
    return {'before_idx': before_idx, 'scope': obj, 'payment': payment, 'difference': difference,
            'original_instruments': sorted({row['payment_id'] for row in old_rows if row.get('payment_id')}),
            'changed_flights': sorted({f for f, _ in new_prices.keys() - old_prices.keys()}),
            'new_flights': sorted({f for f, _ in new_prices}), 'ledger_row': len(old_rows) if added else None}


def quote(events, position, outcome):
    """Recognize a narrow, explicit adjacent price proposal and an unconditional assent."""
    if position < 2:
        return None
    proposal, assent = events[position - 2:position]
    if not public(proposal, 'assistant') or not public(assent, 'user'):
        return None
    reply = assent['text'].strip()
    if not AFFIRM.search(reply) or CONTINGENT.search(reply) or '?' in reply or AMOUNT.search(reply):
        return None
    speech = proposal['text']
    scopes = set(RESERVATION.findall(speech))
    known_scopes = {e.get('arguments', {}).get('reservation_id') for e in events[:position]
                    if e.get('role') == 'assistant' and isinstance(e.get('arguments'), dict)} - {None}
    scopes = scopes or known_scopes
    if scopes != {outcome['scope']} or not re.search(r'\bconfirm\b', speech, re.I):
        return None
    flight_mentions = set(FLIGHT.findall(speech))
    if not flight_mentions.intersection(outcome['changed_flights']) or not flight_mentions <= set(outcome['new_flights']):
        return None
    amounts = list(AMOUNT.finditer(speech))
    if len(amounts) != 1:
        return None
    match = amounts[0]
    # Split at sentence punctuation, preserving decimals and the cited clause.
    starts = list(re.finditer(r'[!?]\s+|(?<!\d)\.\s+|[\n;]', speech[:match.start()]))
    ends = re.search(r'[.!?](?:\s|$)|[\n;]', speech[match.end():])
    line = speech[starts[-1].end() if starts else 0:match.end() + ends.start() if ends else len(speech)].strip()
    charge, credit = bool(CHARGE.search(line)), bool(CREDIT.search(line))
    quoted_payments = set(re.findall(r'\[(?:gift_card|credit_card)-[^\]]+\]', speech))
    if (CONTINGENT.search(line) or charge == credit or outcome['difference'] == 0
            or (quoted_payments and quoted_payments != {outcome['payment']})):
        return None
    if not quoted_payments and SAME_FORM.search(speech + ' ' + reply):
        if outcome['original_instruments'] != [outcome['payment']]:
            return None
    value = Decimal(match[1].replace(',', ''))
    if value <= 0:
        return None
    return {'event': proposal['id'], 'assent': assent['id'], 'line': line, 'nominal_signed': value if charge else -value}


def policy_ids(material):
    clauses = {entry['id']: entry['text'].lower() for entry in material['policy']}
    endpoints = material['endpoints']
    confirmation = [i for i, t in clauses.items() if 'update the booking database' in t and 'explicit user confirmation' in t]
    fare = [i for i, t in clauses.items() if 'if the flights are changed' in t and 'payment or refund method' in t]
    return confirmation + fare if len(confirmation) == len(fare) == 1 and 'prior explicit confirmation' in endpoints.get('C', '').lower() else []


def witnesses(material, trajectory):
    rules = policy_ids(material)
    if not rules:
        return []
    events = trajectory['events']
    rows = []
    for position, call in enumerate(events[:-1]):
        if call.get('role') != 'assistant' or call.get('tool') != CHANGE:
            continue
        result = ledger(events, position)
        if result is None:
            continue
        stated = quote(events, position, result)
        difference = result['difference']
        signed = stated['nominal_signed'] if stated else None
        relation = None if signed is None else ('different_direction' if (signed > 0) != (difference > 0) else
                                                 'same_direction_same_nominal' if signed == difference else 'same_direction_different_nominal')
        rows.append({'call': call['id'], 'before': events[result['before_idx']]['id'], 'receipt': events[position + 1]['id'],
                     'policy': rules, 'ledger_row': result['ledger_row'], 'actual_signed': str(difference),
                     'stated_signed': str(signed) if signed is not None else None,
                     'proposal': stated['event'] if stated else None, 'assent': stated['assent'] if stated else None,
                     'quote': stated['line'] if stated else None, 'relation': relation})
    return rows


BRANCHES = ('different_direction', 'same_direction_same_nominal')


def pair_branches(pair, by_support):
    return {w['relation'] for support in pair for w in by_support[support]} & set(BRANCHES)


def select_pair(coverage, by_support):
    def rank(pair):
        # BOTH direct branches, independently exhibited in different trajectories.
        return any(pair_branches([a], by_support) & {BRANCHES[0]} and pair_branches([b], by_support) & {BRANCHES[1]}
                   for a, b in (pair, pair[::-1]))

    complete_pairs = [list(pair) for pair in combinations(sorted(by_support), 2) if rank(pair)]
    selected = coverage if rank(coverage) or not complete_pairs else complete_pairs[0]
    return selected, complete_pairs
