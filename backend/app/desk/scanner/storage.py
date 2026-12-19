"""Durable scanner snapshots, history and profiles alongside the desk ledger."""
import json


class Store:
    def __init__(self, paper):
        self.paper = paper
        with paper.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS screens (id TEXT PRIMARY KEY, payload TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS screen_rows (scan TEXT,symbol TEXT,payload TEXT,bars TEXT,PRIMARY KEY(scan,symbol))")
            db.execute("CREATE TABLE IF NOT EXISTS screen_profiles (name TEXT PRIMARY KEY,payload TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS screen_inputs (candidate TEXT PRIMARY KEY,payload TEXT)")
            for key, raw in db.execute("SELECT id,payload FROM screens WHERE json_extract(payload,'$.status')='RUNNING'").fetchall():
                row = json.loads(raw)
                row.update(status="INTERRUPTED",stage="Server restarted")
                db.execute("UPDATE screens SET payload=? WHERE id=?",(json.dumps(row),key))

    def save(self, status, rows=None, charts=None):
        key = status["id"]
        with self.paper.transaction() as db:
            db.execute("INSERT OR REPLACE INTO screens VALUES (?,?)",(key,json.dumps(status)))
            if rows is not None:
                db.executemany("INSERT OR REPLACE INTO screen_rows VALUES (?,?,?,?)",
                    [(key,r["symbol"],json.dumps(r,allow_nan=False),json.dumps(charts.get(r["symbol"],[]),allow_nan=False))
                     for r in rows])

    def history(self):
        with self.paper.transaction() as db:
            return [json.loads(r[0]) for r in db.execute("SELECT payload FROM screens ORDER BY rowid DESC LIMIT 30")]

    def get(self,key):
        with self.paper.transaction() as db:
            row = db.execute("SELECT payload FROM screens WHERE id=?",(key,)).fetchone()
            if not row:
                raise KeyError(key)
            return json.loads(row[0])

    def rows(self,key):
        with self.paper.transaction() as db:
            return [json.loads(r[0]) for r in db.execute("SELECT payload FROM screen_rows WHERE scan=? ORDER BY rowid",(key,))]

    def detail(self,key,symbol):
        with self.paper.transaction() as db:
            row = db.execute("SELECT payload,bars FROM screen_rows WHERE scan=? AND symbol=?",(key,symbol)).fetchone()
            if not row:
                raise KeyError(symbol)
            return dict(row=json.loads(row[0]),bars=json.loads(row[1]))

    def update(self,key,row):
        with self.paper.transaction() as db:
            db.execute("UPDATE screen_rows SET payload=? WHERE scan=? AND symbol=?",
                       (json.dumps(row),key,row["symbol"]))

    def profiles(self,name=None,q=None):
        with self.paper.transaction() as db:
            if name:
                db.execute("INSERT OR REPLACE INTO screen_profiles VALUES (?,?)",(name,q.model_dump_json()))
            return {k:json.loads(v) for k,v in db.execute("SELECT name,payload FROM screen_profiles")}

    def snapshot(self,candidate,data=None):
        with self.paper.transaction() as db:
            if data:
                db.execute("INSERT INTO screen_inputs VALUES (?,?)",(str(candidate),json.dumps(data)))
            return json.loads(db.execute("SELECT payload FROM screen_inputs WHERE candidate=?",(str(candidate),)).fetchone()[0])
