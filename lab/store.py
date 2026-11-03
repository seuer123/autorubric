"""Small persistent store; payloads contain evidence, never API credentials."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.execute('CREATE TABLE IF NOT EXISTS objects (kind TEXT,id TEXT,task_id TEXT,payload TEXT,PRIMARY KEY(kind,id))')
            c.execute('CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY,phase TEXT,task_id TEXT,request_hash TEXT,amount REAL,status TEXT,payload TEXT)')

    @contextmanager
    def connect(self):
        c = sqlite3.connect(str(self.path), timeout=30)
        try:
            yield c
            c.commit()
        finally:
            c.close()

    def put(self, kind, item, replace=False):
        with self.connect() as c:
            verb = 'INSERT OR REPLACE' if replace else 'INSERT'
            c.execute(verb+' INTO objects VALUES (?,?,?,?)', (kind, item['id'], item.get('task_id', item['id']), json.dumps(item, ensure_ascii=False)))
        return item

    def get(self, kind, identifier):
        with self.connect() as c:
            r = c.execute('SELECT payload FROM objects WHERE kind=? AND id=?', (kind, identifier)).fetchone()
        return json.loads(r[0]) if r else None

    def list(self, kind, task_id=None):
        with self.connect() as c:
            if task_id:
                rows = c.execute('SELECT payload FROM objects WHERE kind=? AND task_id=? ORDER BY rowid DESC', (kind, task_id)).fetchall()
            else:
                rows = c.execute('SELECT payload FROM objects WHERE kind=? ORDER BY rowid DESC', (kind,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def spent(self):
        with self.connect() as c:
            return c.execute('SELECT COALESCE(SUM(amount),0) FROM calls').fetchone()[0]

    def reserve(self, call_id, phase, task_id, request_hash, amount, limit):
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            spent = c.execute('SELECT COALESCE(SUM(amount),0) FROM calls').fetchone()[0]
            if spent + amount > limit:
                raise ValueError('本轮预算不足。请查看费用记录；不会自动提高上限。')
            c.execute('INSERT INTO calls VALUES (?,?,?,?,?,?,?)', (call_id, phase, task_id, request_hash, amount, 'reserved', '{}'))

    def settle(self, call_id, amount, status, payload):
        with self.connect() as c:
            c.execute('UPDATE calls SET amount=?,status=?,payload=? WHERE id=?', (amount, status, json.dumps(payload, ensure_ascii=False), call_id))

    def calls(self, task_id=None):
        with self.connect() as c:
            sql = 'SELECT id,phase,task_id,amount,status,payload FROM calls'
            rows = c.execute(sql+(' WHERE task_id=?' if task_id else ''), (task_id,) if task_id else ()).fetchall()
        return [dict(id=r[0],phase=r[1],task_id=r[2],amount_usd=r[3],status=r[4],**json.loads(r[5])) for r in rows]
