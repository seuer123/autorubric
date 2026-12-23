"""Cross-check the one permitted case using SQLite rowid assignment and date aggregation."""
from pathlib import Path
import hashlib
import json
import sqlite3
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from project import design, read_parts, secure_database, source_bundle, field_offsets, space
from datetime import datetime, timedelta


def run(parts):
    expected = json.loads((HERE / "reference.json").read_bytes())
    assert design()["release_sha256"] == expected["release_sha256"]
    for p, b in parts.items():
        assert hashlib.sha256(b).hexdigest() == expected["release_members_sha256"][p]
    specs = parts["data/tasks/81be677_3/specs.json"]
    fields, _ = field_offsets(specs, space(specs, 0))
    def field(key):
        a, b = fields[key]
        return json.loads(specs[a:b])
    cutoff = datetime.fromisoformat(field("datetime"))
    assert cutoff.tzinfo is None
    yesterday = (cutoff.date() - timedelta(days=1)).isoformat()
    db = secure_database(parts["data/base_dbs/amazon.db"])
    owner, = [r[0] for r in db.execute("SELECT id FROM users WHERE email=?", (field("supervisor")["email"],))]
    scratch = sqlite3.connect(":memory:")
    scratch.execute("CREATE TABLE scoped_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, mine INTEGER, created_at TEXT)")
    scratch.execute("CREATE TABLE scoped_items (eta TEXT NOT NULL)")
    for oid, stamp in db.execute("SELECT id,created_at FROM orders WHERE user_id=?", (owner,)):
        scratch.execute("INSERT INTO scoped_orders VALUES (?,1,?)", (oid, stamp))
    seq, = db.execute("SELECT seq FROM sqlite_sequence WHERE name='orders'").fetchone()
    scratch.execute("DELETE FROM sqlite_sequence WHERE name='scoped_orders'")
    scratch.execute("INSERT INTO sqlite_sequence VALUES ('scoped_orders',?)", (seq,))
    delta = parts["data/tasks/81be677_3/dbs/amazon.jsonl"].splitlines()
    for line in delta:
        sql, params, many = json.loads(line)
        if sql.startswith("INSERT INTO orders ("):
            # This exact frozen column order is independently checked, no archived SQL executes.
            assert not many and sql == "INSERT INTO orders (created_at, record_hash, user_id, address_id, tax, delivery_fee, gift_wrap_fee, discount, payment_card_id, address_text, payment_card_digits, receipt_download_count) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            mine = params[2] == owner
            scratch.execute("INSERT INTO scoped_orders(mine,created_at) VALUES (?,?)", (mine, params[0] if mine else None))
    matches = list(scratch.execute("SELECT id FROM scoped_orders WHERE mine=1 AND date(created_at)=?", (yesterday,)))
    assert len(matches) == expected["prior_day_order_count"] == 1
    target, = matches[0]
    scratch.executemany("INSERT INTO scoped_items VALUES (?)", db.execute(
        "SELECT expected_delivery_at FROM order_items WHERE order_id=?", (target,)))
    for line in delta:
        sql, params, many = json.loads(line)
        if sql.startswith("INSERT INTO order_items ("):
            assert not many and sql == "INSERT INTO order_items (record_hash, order_id, product_id, ordered_quantity, returned_quantity, gift_wrap_quantity, price, expected_delivery_at, delivered_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
            if params[1] == target:
                scratch.execute("INSERT INTO scoped_items VALUES (?)", (params[7],))
    n, known = scratch.execute("SELECT COUNT(*), COUNT(julianday(eta)) FROM scoped_items").fetchone()
    assert n == known == expected["prior_day_order_items"]
    label, = scratch.execute("SELECT strftime('%d/%m',eta) FROM scoped_items ORDER BY julianday(eta) DESC LIMIT 1").fetchone()
    assert hashlib.sha256(label.encode()).hexdigest() == expected["label_sha256"]
    db.close()
    scratch.close()
    obj = {"task":"81be677_3","prior_day_order_count":len(matches),"prior_day_item_count":n,
           "label_commitment_matches":True,"method":"SQLite autoincrement on an in-memory field-limited projection, SQL date(), julianday() and strftime() over matching items. Both derivations use the same published artifact.",
           "external_actions":0,"raw_values_emitted":0,
           "reference_sha256":hashlib.sha256((HERE/"reference.json").read_bytes()).hexdigest()}
    b = (json.dumps(obj,indent=2)+"\n").encode()
    out = HERE / "crosscheck.json"
    if out.exists():assert out.read_bytes() == b
    else:out.write_bytes(b)
    print("Matched published reference commitment using independent calculation; no date or identity displayed.")


if __name__ == "__main__":
    _, release = source_bundle()
    run(read_parts(release))
