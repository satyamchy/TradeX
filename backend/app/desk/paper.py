"""Single-position paper simulation with atomic state and event writes."""
import json
import sqlite3
from contextlib import contextmanager
from decimal import Decimal as D
from uuid import uuid4
from app.trading.nse_session import now_ist, is_nse_cash_session_open
from .strategy import price, signal, ist
from .risk import check, sale_terms, validate_sale
from .analytics import performance


def initial(symbol):
    return dict(symbol=symbol, cash="100000", daily="0", day="", count=0, position=None,
                mode="Stopped", cursor=0, last=0, mark=None, allocation="25000", loss="500",
                dailyLimit="1500", limit=10, trailing=False, message="Waiting for market data")


class PaperBroker:
    """Paper market fills are synchronous. Real broker writes are never available."""
    def __init__(self, path):
        self.path = path
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS wallets (id TEXT PRIMARY KEY, state TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS events (id TEXT, trace TEXT, payload TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE IF NOT EXISTS audit (payload TEXT)")
            db.execute("CREATE INDEX IF NOT EXISTS event_wallet ON events(id)")
            db.execute("PRAGMA user_version=1")
            for name in ["DEMO","NSE"]:
                db.execute("INSERT OR IGNORE INTO wallets VALUES (?,?)",
                           (name,json.dumps(initial("DEMO" if name=="DEMO" else "RELIANCE"))))

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=4)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def record(self, row):
        with self.transaction() as db:
            db.execute("INSERT INTO audit VALUES (?)",(json.dumps(row),))
            db.execute("DELETE FROM audit WHERE rowid <= last_insert_rowid()-2000")

    def activity(self):
        with self.transaction() as db:
            return [json.loads(r[0]) for r in db.execute("SELECT payload FROM audit ORDER BY rowid DESC LIMIT 100")]

    def snapshot(self, name):
        with self.transaction() as db:
            state = self.read(db,name)
            rows = db.execute("SELECT payload FROM events WHERE id=? ORDER BY rowid DESC LIMIT 200",(name,))
            state["events"] = [json.loads(row[0]) for row in rows]
            exits = db.execute("SELECT payload FROM events WHERE id=? AND json_extract(payload,'$.pnl') IS NOT NULL ORDER BY rowid",(name,))
            state["stats"] = performance(json.loads(row[0]) for row in exits)
            pos = state["position"]
            state["unrealized"] = "0"
            if pos:
                direction = 1 if pos["side"]=="BUY" else -1
                state["unrealized"] = str(direction*(D(state["mark"])-D(pos["entry"]))*pos["quantity"])
            return state

    @staticmethod
    def read(db,name):
        return json.loads(db.execute("SELECT state FROM wallets WHERE id=?",(name,)).fetchone()[0])

    def process(self, name, q, bars, cmd=None):
        with self.transaction() as db:
            s = self.read(db,name)
            action = cmd.action if cmd else "tick"
            if cmd and not db.execute("INSERT OR IGNORE INTO requests VALUES (?)",(str(cmd.key),)).rowcount:
                return "Duplicate request ignored"
            if action=="select":
                if s["position"] or s["mode"]=="Running" or name=="DEMO" or q.symbol=="DEMO":
                    raise ValueError("Stop automation and close paper positions before changing NSE symbol")
                s.update(symbol=q.symbol,last=0,mark=None)
            elif s["symbol"] != q.symbol:
                return "Symbol changed, retry"
            if action=="tick" and not s["position"] and s["mode"]!="Running":
                return "Idle"
            trace = (s["position"] or {}).get("trace",uuid4().hex[:12])
            def event(module, text, **fields):
                s["message"] = text
                row = dict(at=now_ist().isoformat(timespec="seconds"), symbol=s["symbol"],
                           module=module, action=text, trace=trace, **fields)
                db.execute("INSERT INTO events VALUES (?,?,?)",(name,trace,json.dumps(row)))
            def save():
                db.execute("UPDATE wallets SET state=? WHERE id=?",(json.dumps(s),name))
                return s["message"]
            if s["mode"]=="Emergency" and s["position"] and action in ("Running","Paused","Stopped"):
                return "Emergency exit still pending"
            if action in ("Running","Paused","Stopped","Emergency"):
                s["mode"] = action
                event("M5",action)
            if action=="settings":
                s.update(allocation=str(cmd.allocation),loss=str(cmd.loss),dailyLimit=str(cmd.dailyLimit),
                         limit=cmd.limit,trailing=cmd.trailing)
                event("M4","Risk settings saved")
                return save()
            if not bars:
                if action=="exit" and s["position"]:
                    s["mode"]="Emergency"
                    event("M5","Manual exit pending · waiting for market data")
                    return save()
                if action=="tick" and s["message"]=="No market data · retrying":
                    return s["message"]
                event("M2","No market data · retrying")
                return save()
            demo = name=="DEMO"
            i = min(s["cursor"] or 22,len(bars)-1) if demo else len(bars)-1
            if demo and action=="tick" and s["last"] and i+1<len(bars):
                i += 1
            b = bars[i]
            end = b["time"]+300
            t = ist(end)
            fresh = demo or (0 <= now_ist().timestamp()-end < 105 and is_nse_cash_session_open())
            if action in ("BUY","SELL") and s["position"]:
                event("M4","REJECTED · duplicate position")
                return save()
            new = s["last"] != end
            if action=="tick" and not new and (s["mode"]!="Emergency" or not fresh):
                return "Waiting"
            s.update(last=end,cursor=i,mark=str(price(b["close"])),bar=t.isoformat())
            if s["day"]!=str(t.date()):
                s.update(day=str(t.date()),daily="0",count=0)
            entry = D(s["mark"])
            sig = signal(q,bars,i)
            pos = s["position"]
            if pos:
                direction = 1 if pos["side"]=="BUY" else -1
                stop,target = D(pos["stop"]),D(pos["target"])
                low,high = D(str(b["low"])),D(str(b["high"]))
                why,out = None,entry
                if not fresh:
                    event("M5","Stale quote · exit pending")
                    if action=="exit":
                        s["mode"]="Emergency"
                elif action=="exit" or s["mode"]=="Emergency":
                    why="Manual exit"
                elif new and not pos.get("managed") and not pos.get("lossRequest") and not pos.get("holdExits"):
                    opening=price(b["open"])
                    if low<=stop if direction==1 else high>=stop:
                        why,out="Stop",min(opening,stop) if direction==1 else max(opening,stop)
                    elif high>=target if direction==1 else low<=target:
                        why,out="Target",target
                    elif t.strftime("%H:%M") >= "15:15" or pos["day"]!=s["day"]:
                        why="Square off"
                    elif sig["side"] not in ("NO_TRADE",pos["side"]):
                        why="Reverse crossover"
                    elif s["trailing"]:
                        candidate=entry-direction*D(pos["distance"])
                        if direction*(candidate-stop)>0:
                            pos["stop"]=str(candidate)
                if why and pos["side"]=="BUY" and pos.get("managed"):
                    pending = db.execute("SELECT json_extract(data,'$.approval.id') FROM guardian WHERE id=?",
                                         (pos["trace"],)).fetchone()
                    if pending and pending[0]:
                        s["message"] = "Loss approval required · open Positions"
                        return save()
                if why:
                    pnl=direction*(out-D(pos["entry"]))*pos["quantity"]
                    if pos["side"]=="BUY":
                        # Stop, reversal, emergency and manual exits use the same loss gate.
                        qty = pos["quantity"]
                        out = min(out,entry)
                        terms = sale_terms(pos["entry"],qty,out)
                        if D(terms["net"])<0:
                            if not pos.get("lossRequest"):
                                pos["lossRequest"] = dict(id=str(uuid4()),limit=str(out),quantity=qty,
                                    created=now_ist().isoformat(),reason=why,**terms)
                                event("M5","Loss approval required · open Positions",net=terms["net"])
                                self.guardian_event(db,s,"Loss approval required",net=terms["net"],reason=why)
                            return save()
                        if pos.get("lossRequest"):
                            return save()
                        pnl = D(validate_sale(pos["entry"],qty,qty,out,entry)["net"])
                        self.guardian_event(db,s,"Paper LIMIT filled",pnl=str(pnl),quantity=qty,
                                            fees=terms["fees"],limit=str(out),reason=why)
                    s.update(position=None,cash=str(D(s["cash"])+pnl),daily=str(D(s["daily"])+pnl))
                    event("M5","FILLED · "+why,pnl=str(pnl),price=str(out),quantity=pos["quantity"],strategy=pos["strategy"])
                return save()
            if demo and i==len(bars)-1:
                s.update(mode="Stopped",cursor=0,last=0)
                event("M5","Replay complete · start again to replay")
                return save()
            auto = action=="tick" and s["mode"]=="Running"
            if auto:
                event("M3",sig["side"],reason=sig["reason"],bar=sig["timestamp"])
            if action in ("BUY","SELL") or (auto and sig["entry"]):
                side = sig["side"] if auto else action
                sign = 1 if side=="BUY" else -1
                distance = abs(entry-D(sig["stop"])) if auto else cmd.distance
                stop,target = entry-sign*distance, entry+sign*2*distance
                qty = min(int(D(s["loss"])/distance),int(min(D(s["allocation"]),D(s["cash"]))/entry)) if auto else cmd.quantity
                ready = fresh and t.strftime("%H:%M")<"14:45" and i>=21 and bars[i-1]["time"]+300==b["time"]
                reason = check(s,side,entry,stop,target,qty,ready)
                if s["mode"] in ("Paused","Emergency"):
                    reason="Entries paused"
                if reason:
                    event("M4","REJECTED · "+reason)
                else:
                    event("M4","APPROVED · within paper limits",risk=str(distance*qty))
                    s["count"]+=1
                    s["position"]=dict(side=side,entry=str(entry),quantity=qty,stop=str(stop),
                        target=str(target),distance=str(distance),trace=trace,day=s["day"],
                        strategy="EMA 9/21" if auto else "Manual",opened=t.isoformat(),
                        reason=sig["reason"] if auto else "")
                    event("M5","FILLED · "+side,price=str(entry),quantity=qty)
            return save()




    @staticmethod
    def guardian_event(db,s,action,**fields):
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='guardian_events'").fetchone():
            from modules.M5_position_monitoring.agents.position_guardian.store import record
            record(db,dict(id=s["position"]["trace"],symbol=s["symbol"]),action,**fields)

    @staticmethod
    def guarded_fill(db, row, quantity, limit, approved=None):
        """Atomic, marketable paper LIMIT fill. Never calls the real order gateway."""
        from .risk import validate_sale
        terms = validate_sale(row["average"],row["available"],quantity,limit,D(row["price"]),approved)
        if row.get("wallet"):
            name = row["wallet"]
            s = PaperBroker.read(db,name)
            pos = s["position"]
            if (not pos or pos["side"]!="BUY" or pos["trace"]!=row["id"] or
                    pos["quantity"]!=row["quantity"] or s["mark"]!=row["price"]):
                raise ValueError("Position changed. Refresh before selling")
            pnl = D(terms["net"])
            s["cash"] = str(D(s["cash"])+pnl)
            s["daily"] = str(D(s["daily"])+pnl)
            pos["quantity"] -= quantity
            pos.pop("lossRequest",None)
            if pos["quantity"]==0:
                s["position"] = None
            s["message"] = "Guardian paper LIMIT filled"
            db.execute("UPDATE wallets SET state=? WHERE id=?",(json.dumps(s),name))
            event = dict(at=now_ist().isoformat(),symbol=s["symbol"],trace=pos["trace"],
                         module="M5",action=s["message"],quantity=quantity,price=str(limit),
                         strategy=pos["strategy"],pnl=str(pnl),fees=terms["fees"])
            db.execute("INSERT INTO events VALUES (?,?,?)",(name,pos["trace"],json.dumps(event)))
        return terms
