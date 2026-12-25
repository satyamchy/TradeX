"""Single-position paper simulation with atomic state and event writes."""
from .ledger import Ledger
from app.command import wallet_repository
from models.trading import logs, preferences, journeys
from decimal import Decimal as D
from uuid import uuid4
from app.trading.nse_session import now_ist, is_nse_cash_session_open
from .strategy import price, signal, ist
from .risk import check, sale_terms, validate_sale
from .analytics import performance


def initial(symbol):
    return dict(symbol=symbol, requireApproval=True, strategy="EMA", cash="100000", daily="0", day="", count=0, position=None,
                mode="Stopped", cursor=0, last=0, mark=None, allocation="25000", loss="500",
                dailyLimit="1500", limit=10, trailing=False, message="Waiting for market data")


class PaperBroker:
    """Paper market fills are synchronous. Real broker writes are never available."""
    def __init__(self, engine, user_id):
        self.controls = dict(trading=True, buying=True, selling=True, ai_analysis=True)
        self.ledger = Ledger(engine,user_id)
        self.owner_id = int(user_id[:15],16)
        with self.transaction() as db:
            for name in ("DEMO","NSE"):
                if db.wallet(name) is None:
                    db.save_wallet(name,initial("DEMO" if name=="DEMO" else "RELIANCE"))

    def atr(self,strategy):
        with self.transaction() as db:
            return (db.state(preferences,"name","atr") or {}).get(strategy,1)

    def agent_enabled(self,name):
        with self.transaction() as db:
            return (db.state(preferences,"name","agents") or {}).get(name,name!="weekly")

    def allows(self, side):
        controls = self.controls
        return controls["trading"] and controls["buying" if side == "BUY" else "selling"]

    def transaction(self):
        return self.ledger.transaction()

    def record(self, row):
        with self.transaction() as db:
            db.log(row)

    def activity(self):
        with self.transaction() as db:
            return list(db.conn.scalars(db.query(logs,logs.c.details).order_by(logs.c.created_at.desc()).limit(100)))

    def snapshot(self, name):
        with self.transaction() as db:
            state = self.read(db,name)
            history = db.cached_history(wallet=name)
            state["maxPositions"]=(db.state(preferences,"name","limits") or {}).get("maxPositions",2)
            state["events"] = history[:200]
            state["stats"] = performance(row for row in reversed(history) if row.get("pnl") is not None)
            pos = state["position"]
            state["unrealized"] = "0"
            if pos:
                direction = 1 if pos["side"]=="BUY" else -1
                state["unrealized"] = str(direction*(D(state["mark"])-D(pos["entry"]))*pos["quantity"])
            return state

    @staticmethod
    def read(db,name):
        return db.wallet(name)

    def process(self, name, q, bars, cmd=None):
        with self.transaction() as db:
            s = self.read(db,name)
            action = cmd.action if cmd else "tick"
            if action == "Running" and not self.controls["trading"]:
                raise ValueError("Trading disabled in Profile")
            if action in ("BUY","SELL") and not self.allows(action):
                raise ValueError(f"{action} disabled in Profile")
            if action == "tick" and not self.controls["trading"]:
                return "Trading disabled"
            if cmd and not db.claim("paper",cmd.key):
                return "Duplicate request ignored"
            if cmd and cmd.expectedSymbol and cmd.expectedSymbol!=s["symbol"]:
                raise ValueError("Wallet symbol changed. Review again.")
            pending=s.get("pendingEntry")
            approving=action=="approve_entry"
            if action in ("approve_entry","reject_entry"):
                if not pending or str(cmd.approval)!=pending["id"] or s["mode"]!="Running":
                    raise ValueError("Entry approval expired")
            if pending and action in ("BUY","SELL","Running","select"):
                raise ValueError("Resolve the pending entry first")
            if action=="select":
                if s["position"] or s["mode"]=="Running" or name=="DEMO" or q.symbol=="DEMO":
                    raise ValueError("Stop automation and close paper positions before changing NSE symbol")
                s.update(symbol=q.symbol,last=0,mark=None)
            elif s["symbol"] != q.symbol:
                return "Symbol changed, retry"
            if action=="tick" and not s["position"] and s["mode"]!="Running":
                return "Idle"
            trace = (s["position"] or pending or {}).get("trace",uuid4().hex[:12])
            if action=="Running":
                s["researchJourney"]=cmd.journey
            if action in ("BUY","SELL") and cmd.journey and not s["position"]:
                db.put(journeys,{"symbol":s["symbol"],"child":trace},parent=cmd.journey)
            journey_id = (s["position"] or pending or {}).get("journey_id")
            def event(module, text, **fields):
                nonlocal journey_id
                s["message"] = text
                row = dict(at=now_ist().isoformat(timespec="seconds"), symbol=s["symbol"],
                           module=module, action=text, trace=trace, **fields)
                row.update(correlation_id=trace,position_id=trace if s["position"] or "FILLED" in text else None)
                if cmd:
                    row["request_id"]=str(cmd.key)
                if "FILLED" in text:
                    row.update(order_id=str(cmd.key) if cmd else uuid4().hex,trade_id=uuid4().hex)
                if not journey_id and not s["position"] and (
                        action in ("BUY","SELL") or (module=="M3" and fields.get("output",{}).get("entry"))):
                    source = cmd.journey if cmd else s.get("researchJourney")
                    journey_id = wallet_repository.begin(db,name,s["symbol"],source)
                if journey_id:
                    row["journey_id"] = journey_id
                    wallet_repository.record(db,journey_id,row,s["position"])
                db.event("paper",name,trace,row)
            def save():
                db.save_wallet(name,s)
                return s["message"]
            if pending:
                if action in ("Paused","Stopped","Emergency","settings","reject_entry","policy"):
                    s.pop("pendingEntry")
                    event("M4","Entry rejected" if action=="reject_entry" else "Entry cancelled")
                    if action=="reject_entry":
                        return save()
                elif action=="tick":
                    if name=="DEMO" or now_ist().timestamp()<pending["end"]+105:
                        return "Waiting for approval"
                    s.pop("pendingEntry")
                    event("M4","REJECTED · expired entry")
                    return save()
                elif not approving:
                    raise ValueError("Resolve the pending entry first")
            if action=="Running" and not (db.state(preferences,"name","strategies") or {}).get(s.get("strategy","EMA"),True):
                raise ValueError("Enable this strategy in Strategies before starting")
            if action=="policy":
                if s["mode"]=="Running" or s["position"]:
                    raise ValueError("Stop automation and close positions before policy changes")
                s.update(requireApproval=cmd.requireApproval,strategy=cmd.strategy)
                event("M4","Automation policy saved",strategy=cmd.strategy,requireApproval=cmd.requireApproval)
                return save()
            if s["mode"]=="Emergency" and s["position"] and action in ("Running","Paused","Stopped"):
                return "Emergency exit still pending"
            if action in ("Running","Paused","Stopped","Emergency"):
                s["mode"] = action
                event("M5",action)
            if action=="settings":
                s.update(allocation=str(cmd.allocation),loss=str(cmd.loss),dailyLimit=str(cmd.dailyLimit),
                         limit=cmd.limit,trailing=cmd.trailing)
                if cmd.maxPositions is not None:
                    db.save(preferences,"name","limits",{"maxPositions":cmd.maxPositions})
                event("M4","Risk settings saved",allocation=s["allocation"],loss=s["loss"],dailyLimit=s["dailyLimit"],limit=s["limit"],maxPositions=cmd.maxPositions)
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
            q.atr_multiplier=(db.state(preferences,"name","atr") or {}).get(q.strategy,1)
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
                if why and not self.allows("SELL" if direction == 1 else "BUY"):
                    event("M5","Exit blocked by Profile controls")
                    return save()
                if why and pos["side"]=="BUY" and pos.get("managed"):
                    if (db.guardian(pos["trace"]) or {}).get("approval"):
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
            auto = (action=="tick" or approving) and s["mode"]=="Running"
            if approving:
                s.pop("pendingEntry")
                if not fresh or end!=pending["end"] or sig["side"]!=pending["side"] or str(entry)!=pending["price"]:
                    event("M4","REJECTED · signal changed or expired")
                    return save()
            if auto:
                event("M3",sig["side"],reason=sig["reason"],bar=sig["timestamp"],decision_id=trace,output=sig)
            if auto and sig["entry"] and s.get("researchJourney") and not approving:
                db.put(journeys,{"symbol":s["symbol"],"child":trace},parent=s["researchJourney"])
            if action in ("BUY","SELL") or (auto and sig["entry"]):
                side = sig["side"] if auto else action
                if not self.allows(side):
                    event("M4",side+" disabled in Profile")
                    return save()
                sign = 1 if side=="BUY" else -1
                distance = abs(entry-D(sig["stop"])) if auto else cmd.distance
                stop,target = entry-sign*distance, entry+sign*2*distance
                qty = min(int(D(s["loss"])/distance),int(min(D(s["allocation"]),D(s["cash"]))/entry)) if auto else cmd.quantity
                ready = fresh and t.strftime("%H:%M")<"14:45" and i>=21 and bars[i-1]["time"]+300==b["time"]
                reason = check(s,side,entry,stop,target,qty,ready)
                if (db.state(preferences,"name","limits") or {}).get("maxPositions",2)==1 and db.wallet("NSE" if name=="DEMO" else "DEMO")["position"]:
                    reason="Account open position limit"
                from app.command.session_repository import current
                command = current(db)
                if command and command["config"]["mode"]=="PAPER" and (command["position"] or command["pending"]):
                    if ((command["position"] or command["pending"])["symbol"]==s["symbol"]
                            or (db.state(preferences,"name","limits") or {}).get("maxPositions",2)
                            <= 1+bool(db.wallet("NSE" if name=="DEMO" else "DEMO")["position"])):
                        reason="Command session exposure or pending approval"
                if auto and not (db.state(preferences,"name","strategies") or {}).get(q.strategy,True):
                    reason="Strategy disabled"
                if s["mode"] in ("Paused","Emergency"):
                    reason="Entries paused"
                if approving and (qty!=pending["quantity"] or str(stop)!=pending["stop"] or str(target)!=pending["target"]):
                    reason="Approval terms changed"
                if reason:
                    event("M4","REJECTED · "+reason)
                else:
                    event("M4","APPROVED · within paper limits",risk=str(distance*qty))
                    if auto and s.get("requireApproval",True) and not approving:
                        s["pendingEntry"]=dict(id=str(uuid4()),journey_id=journey_id,trace=trace,end=end,price=str(entry),
                            stop=str(stop),target=str(target),quantity=qty,side=side)
                        event("M4","Purchase approval required",quantity=qty,price=str(entry),side=side)
                        return save()
                    if approving:
                        event("M4","Entry approved by user",approval=pending["id"])
                    s["count"]+=1
                    s["position"]=dict(journey_id=journey_id,side=side,entry=str(entry),quantity=qty,stop=str(stop),
                        target=str(target),distance=str(distance),trace=trace,day=s["day"],
                        strategy=sig["strategy"] if auto else "Manual",opened=t.isoformat(),
                        reason=sig["reason"] if auto else "")
                    event("M5","FILLED · "+side,price=str(entry),quantity=qty)
            return save()




    @staticmethod
    def guardian_event(db,s,action,**fields):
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
            db.save_wallet(name,s)
            event = dict(at=now_ist().isoformat(),symbol=s["symbol"],trace=pos["trace"],
                         module="M5",action=s["message"],quantity=quantity,price=str(limit),
                         strategy=pos["strategy"],pnl=str(pnl),fees=terms["fees"])
            if pos.get("journey_id"):
                event["journey_id"] = pos["journey_id"]
                wallet_repository.record(db,pos["journey_id"],event,s["position"])
            db.event("paper",name,pos["trace"],event)
        return terms
