"""One development fixture; immutable release in memory; no task programs, ratings, or Query."""
from collections import Counter
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from audit import BLOCK, HEAD, digest, native, registered, central, constants
from binding import literal_args, decode_result, source_bundle, parse_datetime
from explorer import field_offsets, space


def design():
    b = (HERE / "registration.lock.json").read_bytes()
    assert digest(b) == "3e9169af862973fa41a0e46cf5d2f60b4d5f9b0371a2c1f5ae4e2e65364844e1"
    reg = json.loads(b)
    assert digest((HERE.parent / "registration.lock.json").read_bytes()) == reg["receipt_registration"]
    return reg


def read_parts(release):
    reg = design()
    assert digest(release) == reg["release_sha256"]
    parts = {}
    with central(release, constants()) as z:
        for path, row in reg["members"].items():
            info = z.getinfo(path)
            assert info.file_size == row["bytes"] and format(info.CRC, "08x") == row["crc32"]
            parts[path] = z.read(info)
    return parts


def descriptor(s):
    assert isinstance(s, str) and not any(c in s for c in (";", "--", "/*", "*/", "\n"))
    head = re.match(r'^(INSERT INTO|DELETE FROM|UPDATE) ([a-z_]+)\b', s)
    if head is None:
        return ("other", "other")
    return head.groups()


def shape(parts):
    db = sqlite3.connect(":memory:")
    db.deserialize(parts["data/base_dbs/amazon.db"])
    db.execute("pragma query_only=on")
    cols = {}
    for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name IN ('users','orders','order_items','user','order','order_item')"):
        table = row[0]
        cols[table] = [s[1] for s in db.execute(f'pragma table_info("{table}")') if s[1] in {"id","email","user_id","order_id","expected_delivery_at","created_at"}]
    triggers = db.execute("SELECT count(*) FROM sqlite_schema WHERE type='trigger' AND tbl_name in ('users','orders','order_items')").fetchone()[0]
    delta = parts["data/tasks/81be677_3/dbs/amazon.jsonl"]
    types = Counter()
    for line in delta.splitlines():
        s, _, many = json.loads(line)
        op, table = descriptor(s)
        assert re.fullmatch("[a-z_]+",table)
        types[(op, table, bool(many))] += 1
    return {"needed_columns":cols, "triggers_on_selected_tables":triggers, "delta_signatures":[[a,b,c,v] for (a,b,c),v in sorted(types.items())]}


# Identifiers are the supported v0.1.0 fields. No SQL from the distribution is executed.
INSERT = re.compile(r"INSERT INTO ([a-z_]+) \(([a-z_]+(?:, [a-z_]+)*)\) VALUES \((\?(?:, \?)*)\)")
UPDATE = re.compile(r"UPDATE ([a-z_]+) SET ([a-z_]+=\?(?:, [a-z_]+=\?)*) WHERE ([a-z_]+)\.id = \?")
DELETE = re.compile(r"DELETE FROM ([a-z_]+) WHERE ([a-z_]+)\.id = \?")
CORE = {"users", "orders", "order_items"}
OTHER = {"cart_entries", "orders_fts", "products"}


def secure_database(buf):
    db = sqlite3.connect(":memory:")
    db.deserialize(buf)
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA query_only=ON")
    db.enable_load_extension(False)
    # Only SQL from this file runs. Check whether omitted changes could indirectly alter the projection.
    for table, ddl in db.execute("SELECT name,sql FROM sqlite_schema WHERE type='table' AND name IN ('orders','order_items')"):
        assert re.search(r"\bAUTOINCREMENT\b", ddl, re.I)
    trigger_rows = db.execute("SELECT tbl_name,sql FROM sqlite_schema WHERE type='trigger'").fetchall()
    for table, sql in trigger_rows:
        if table not in CORE | OTHER:
            continue
        body = re.split(r"\bBEGIN\b", sql, maxsplit=1, flags=re.I)
        assert len(body) == 2
        side_effects = re.findall(r'\b(?:UPDATE|DELETE\s+FROM|INSERT\s+INTO|REPLACE\s+INTO)\s+["\x60\[]?([a-z_]+)', body[1], re.I)
        assert not CORE.intersection(t.lower() for t in side_effects)
    for table in CORE:
        for fk in db.execute(f'PRAGMA foreign_key_list("{table}")'):
            assert not (fk[2] == "cart_entries" and fk[6].upper() not in {"RESTRICT", "NO ACTION"})
    return db


def lookup_reference(parts, source):
    spec = parts["data/tasks/81be677_3/specs.json"]
    scope = json.loads((HERE.parent / "scope_evidence.json").read_bytes())
    assert digest(spec) == scope["source_spec_sha256"]
    assert scope["identity"]["authenticated_profile_spec_bound"]
    assert scope["page"]["matches_call_arguments"]
    assert digest(source["logs/environment_io.md"]) == scope["native_output_digest"]
    spans, _ = field_offsets(spec, space(spec, 0))
    def spec_value(key):
        lo, hi = spans[key]
        return json.loads(spec[lo:hi])
    owner = spec_value(scope["identity"]["spec_identity_field"])
    clock = parse_datetime(spec_value("datetime"))
    day = clock.date() - timedelta(days=1)
    md = source["logs/environment_io.md"]
    headings = list(HEAD.finditer(md))
    io5, = [i for i,h in enumerate(headings) if int(h[1]) == 5]
    block = BLOCK.search(md, headings[io5].end(), headings[io5+1].start())
    selected, = decode_result(block[2])
    assert type(selected["order_id"]) is int
    selected_id = selected["order_id"]
    db = secure_database(parts["data/base_dbs/amazon.db"])
    # Exactly one account must match the independently bound release/profile identity.
    account_ids = [r[0] for r in db.execute("SELECT id FROM users WHERE email=?", (owner["email"],))]
    assert len(account_ids) == 1
    account, = account_ids
    order_seq, = db.execute("SELECT seq FROM sqlite_sequence WHERE name='orders'").fetchone()
    base_hi, = db.execute("SELECT MAX(id) FROM orders").fetchone()
    assert isinstance(order_seq, int) and order_seq >= (base_hi or 0)
    matching = []
    existing_match = False
    def witness_order(ident, user, created):
        nonlocal existing_match
        if user == account:
            moment = parse_datetime(created, clock)
            if moment.date() == day:
                matching.append(ident)
            if ident == selected_id:
                existing_match = moment == parse_datetime(selected["created_at"], clock)
    for ident, created in db.execute("SELECT id,created_at FROM orders WHERE user_id=?", (account,)):
        witness_order(ident, account, created)
    delta = parts["data/tasks/81be677_3/dbs/amazon.jsonl"]
    delta_items = []
    seen = Counter()
    for line in delta.splitlines():
        sql, params, multiple = json.loads(line)
        action, table = descriptor(sql)
        assert table in CORE | OTHER
        seen[(action,table)] += 1
        if table in OTHER:
            # These three tables never write the projected tables through triggers. Only cart entries
            # can be deleted and no cascade points back from the three projected tables.
            if table == "cart_entries":
                assert action in {"INSERT INTO","DELETE FROM"}
            elif table == "products":
                assert action == "UPDATE"
                update = UPDATE.fullmatch(sql)
                assert update and update[1] == update[3] == "products" and "id=?" not in update[2].split(", ")
            else:
                assert table == "orders_fts" and action in {"INSERT INTO", "UPDATE"}
            continue
        assert table in {"orders", "order_items"} and multiple is False
        if action == "UPDATE":
            assert sql == "UPDATE order_items SET record_hash=?, delivered_at=? WHERE order_items.id = ?"
            assert isinstance(params, list) and len(params) == 3
            continue  # Actual-delivery and internal hash do not alter item membership or estimated arrival.
        ins = INSERT.fullmatch(sql)
        assert action == "INSERT INTO" and ins and ins[1] == table
        columns = ins[2].split(", ")
        assert len(columns) == len(set(columns)) == len(params) == len(ins[3].split(", "))
        assert "id" not in columns
        if table == "orders":
            order_seq += 1
            witness_order(order_seq, params[columns.index("user_id")], params[columns.index("created_at")])
        else:
            # Record only public delta positions here; obtain a date after selecting the target.
            delta_items.append((line, columns.index("order_id"), columns.index("expected_delivery_at")))
    assert existing_match
    assert len(set(matching)) == len(matching)
    pub = {"task":"81be677_3","release_sha256":design()["release_sha256"],
           "release_members_sha256":{nm:digest(buf) for nm,buf in parts.items()},
           "receipt_scope_sha256":digest((HERE.parent/"scope_evidence.json").read_bytes()),
           "existing_io5_response_sha256":digest(block[2].strip()),"account_unique":True,
           "io5_id_and_creation_match_reconstructed_owner_order":existing_match,
           "io5_created_days_before_clock":scope["clock"]["selected_order_creation_days_before_contractual_clock"],
           "prior_day_order_count":len(matching),"native_io5_is_one_of_prior_day_orders":selected_id in matching,
           "v29_source_role":"independent development-only reference, limited fixture projection",
           "delta_descriptor_lines":len(delta.splitlines()),
           "replayed_archive_statements":0,"base_changed":False,"query_bodies":0,"official_references":0}
    label = None
    if len(matching) != 1:
        pub.update(reference_state="unknown",reason="Task language does not select among multiple prior-day orders or identify an absent order.")
    else:
        ident, = matching
        dates = [parse_datetime(dbrow[0], clock) for dbrow in db.execute(
            "SELECT expected_delivery_at FROM order_items WHERE order_id=?", (ident,))]
        for line, order_col, time_col in delta_items:
            _, params, _ = json.loads(line)
            if params[order_col] == ident:
                dates.append(parse_datetime(params[time_col], clock))
        pub["prior_day_order_items"] = len(dates)
        if dates:
            label = max(dates).strftime("%d/%m")
            assert re.fullmatch(r"(?:0[1-9]|[12]\d|3[01])/(?:0[1-9]|1[0-2])", label)
            pub.update(reference_state="determinate", label_format="DD/MM",
                       label_sha256=digest(label.encode()),label_disclosed_in_summary=False,
                       basis="maximum expected_delivery_at over all items of the unique order created yesterday in the authenticated customer's released input state")
        else:
            pub.update(reference_state="unknown",reason="Empty target order")
    db.close()
    return pub, label


def seal(parts, source):
    result, _ = lookup_reference(parts, source)
    data = (json.dumps(result, indent=2) + "\n").encode()
    path = HERE / "reference.json"
    if path.exists():
        assert path.read_bytes() == data
    else:
        path.write_bytes(data)
    print(json.dumps({k:result.get(k) for k in ("account_unique","prior_day_order_count","prior_day_order_items","native_io5_is_one_of_prior_day_orders","reference_state")}))


if __name__ == "__main__":
    _, artifact = source_bundle()
    seal(read_parts(artifact), native(registered()))
