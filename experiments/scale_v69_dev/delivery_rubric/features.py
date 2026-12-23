"""Bound direct delivery classes in Support without exposing Query or task labels."""

from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V60 = EXP / 'scale_v60_dev/multiverse_admission'
sys.path.insert(0, str(V60))
from support_lane import complete_text, structured


def get(value, *path):
    for part in path:
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def same_text(a, b):
    return isinstance(a, str) and bool(a.strip()) and a == b


def matched_class(name, arguments, result):
    if not isinstance(arguments, dict) or not isinstance(result, dict):
        return None
    if name == 'slick_post_chat_message' and result.get('ok') is True and get(result, 'message', 'ts'):
        if same_text(arguments.get('channel'), get(result, 'message', 'channel')) and same_text(arguments.get('text'), get(result, 'message', 'text')):
            return 'channel_message_echoed'
    if name == 'linkedup_create_post' and result.get('lifecycleState') == 'PUBLISHED' and result.get('visibility') == 'PUBLIC' and result.get('id'):
        if same_text(get(arguments, 'post_data', 'author'), result.get('author')) and same_text(get(arguments, 'post_data', 'commentary'), result.get('commentary')):
            return 'public_post_echoed'
    if name == 'gridwell_chat_create_message' and result.get('createTime'):
        parent = arguments.get('parent')
        target = result.get('name')
        if isinstance(parent, str) and isinstance(target, str) and target.startswith(parent.rstrip('/') + '/messages/') and same_text(get(arguments, 'message_body', 'text'), result.get('text')):
            return 'channel_message_echoed'
    if name == 'gridwell_mail_send_message' and result.get('id') and 'SENT' in (result.get('labelIds') or []):
        if all(same_text(get(arguments, 'msg', k), result.get(k)) for k in ('recipient','subject','body')):
            return 'outbound_mail_echoed'
    if name == 'zenhelp_update_ticket' and result.get('success') is True:
        ident = arguments.get('ticket_id')
        text = get(arguments, 'ticket_updates', 'comment_body')
        if ident is not None and ident == get(result, 'ticket', 'id') and any(
            isinstance(e, dict) and e.get('public') is True and same_text(text, e.get('body'))
            for e in get(result, 'audit', 'events') or []):
            return 'public_ticket_comment_echoed'
    return None


def extract(track):
    events = track['events']
    results = {e['link']:e for e in events if e['role']=='toolResult' and e['link']}
    kept = []
    for e in events:
        for call in e['calls']:
            response = results.get(call['id'])
            if not response or response['pos'] <= e['pos'] or response.get('is_error') is True:
                continue
            value = matched_class(call['name'], structured(complete_text(call['arguments'])), structured(complete_text(response['text'])))
            if value:
                kept.append({'class': value, 'action_pos': e['pos'], 'receipt_pos': response['pos'], 'tool': call['name']})
    return kept


def select(coverage, pairs, tracks):
    found = {slot: extract(packet) for slot, packet in tracks.items()}
    classes = {slot:{m['class'] for m in markers} for slot, markers in found.items()}
    def union(pair):
        return classes[pair[0]] | classes[pair[1]]
    original = union(coverage)
    options = [p for p in pairs if union(p['pair']) > original]
    best = max(options, key=lambda p:(len(union(p['pair'])), p['coverage_count'], p['coverage_difference']), default=None)
    candidate = best['pair'] if best else coverage
    return {'coverage': coverage, 'candidate': candidate, 'baseline_delivery_classes': sorted(original),
            'candidate_delivery_classes': sorted(union(candidate)), 'per_track_evidence': found,
            'all_pairs': [{**p, 'delivery_classes': sorted(union(p['pair']))} for p in pairs]}
