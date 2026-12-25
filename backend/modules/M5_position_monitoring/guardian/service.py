"""M5 orchestration. Model calls stay outside transactions and cannot set policies."""
from modules.M6_activity.workspace import record_guardian
from time import perf_counter
from decimal import Decimal as D
from threading import Lock
from uuid import NAMESPACE_URL,uuid4,uuid5

from modules.M5_position_monitoring.approvals import sale_terms, tick, validate_sale
from utils.nse_session import now_ist
from modules.M5_position_monitoring.service import PositionMonitoringService
from schemas.portfolio_schema import PositionMonitorInput,MonitorRules,MarketObservation
from models import guardian as store
from modules.M5_position_monitoring.guardian import evidence as tools
from modules.M5_position_monitoring.guardian.agent import PositionGuardianAgent
from config.guardian import Config
from schemas.guardian_schema import Rules


class Triggers:
    """Use M5's trigger protocol inside the same transaction as the fill."""
    def __init__(self,db):
        self.db = db

    def record_trigger(self,*,position_id,reason,policy_version,**kwargs):
        key = uuid5(position_id,reason+":"+policy_version)
        return key,self.db.claim("guardian",key)


class GuardianService:
    def __init__(self,paper,market,scope,config=None):
        self.paper,self.market,self.scope = paper,market,scope
        self.config = config or Config()
        self.agent = PositionGuardianAgent(self.config)
        self.inference = Lock()
        self.books = []

    def sync(self,account):
        rows = tools.broker_rows(account,self.scope)
        with self.paper.transaction() as db:
            previous = {r["id"]:r for r in self.books}
            if account.get("status")=="Connected" and all(account.get(k) is not None for k in ("Holdings","Positions","Orders","Trades")):
                keys = {r["id"] for r in rows}
                for old in previous.values():
                    if old["id"] not in keys:
                        state = store.read(db,old["id"])
                        state.update(settings=Rules().model_dump(mode="json"),sold=0,approval=None,
                                     version=state["version"]+1,analysis=None,high=None,status="Closed at broker")
                        store.save(db,old["id"],state)
                        record_guardian(db,old,"Broker exposure closed")
                for order in account["Orders"]:
                    if order.get("transactionType")!="SELL" or not order.get("orderId"):
                        continue
                    event = (order["orderId"],order.get("orderStatus"),order.get("filledQty"),order.get("updateTime"))
                    event_key = str(uuid5(NAMESPACE_URL,self.scope+str(event)))
                    if db.claim("guardian",event_key):
                        for item in [*rows,*previous.values()]:
                            if item["securityId"]==str(order.get("securityId")):
                                record_guardian(db,item,"Broker sell update",order=order["orderId"],
                                    status=order.get("orderStatus"),filled=order.get("filledQty"),
                                    price=order.get("averageTradedPrice"))
                                break
            for row in rows:
                key = row["id"]
                state = store.read(db,key)
                signature = [row["quantity"],row["average"],row.get("buyOrder")]
                if state.get("signature") and state["signature"]!=signature:
                    state.update(settings=Rules().model_dump(mode="json"),high=None,approval=None,
                                 analysis=None,version=state["version"]+1,status="Broker changed · review settings")
                    record_guardian(db,row,"Reconciled position change",quantity=row["quantity"])
                if previous.get(key,{}).get("pending",[])!=row["pending"]:
                    record_guardian(db,row,"Sell book changed",pending=len(row["pending"]))
                if row["pending"] and (state["approval"] or state["settings"]["auto"]):
                    state["settings"]["auto"]=False
                    state.update(approval=None,version=state["version"]+1,status="Pending sell · automation suspended")
                state["signature"] = signature
                store.save(db,key,state)
            self.books = rows

    def _rows(self,db):
        rows = [r.copy() for r in self.books]
        for wallet in ("NSE","DEMO"):
            r = tools.paper_row(wallet,self.paper.read(db,wallet))
            if r:
                rows.append(r)
        for r in rows:
            state = store.read(db,r["id"])
            if not r.get("wallet") and (not tools.recent(r.get("observed"),120)
                    or not tools.recent(r.get("quotedAt"),45) or not tools.is_nse_cash_session_open()):
                r["blocked"] = r["blocked"] or "Stale quote"
            r["available"] = max(0,r["available"]-state["sold"])
            r.update(state)
            if r.get("lossRequest"):
                r["approval"] = r["lossRequest"]
            if r["average"] and r["price"]:
                r["pnl"] = str((D(r["price"])-D(r["average"]))*r["quantity"])
                if r["available"]:
                    size = min(r["settings"]["quantity"] or r["available"],r["available"])
                    r["terms"] = sale_terms(r["average"],size,r["price"])
            if not r["available"]:
                r["blocked"] = r["blocked"] or "No unsold paper quantity"
        return rows

    def view(self):
        with self.paper.transaction() as db:
            return self._rows(db)

    def _position(self,db,key):
        row = next((r for r in self._rows(db) if r["id"]==key),None)
        if not row:
            raise ValueError("Position no longer open")
        return row

    def _wallet_policy(self,db,row,enabled):
        if row.get("wallet"):
            wallet = row["wallet"]
            s = self.paper.read(db,wallet)
            pos = s["position"]
            pos.update(managed=enabled,holdExits=True)
            pos.pop("lossRequest",None)
            if s["mode"]=="Emergency":
                s["mode"]="Paused"
            db.save_wallet(wallet,s)

    def _sell(self,db,row,state,qty,limit,reason,grant=None):
        if not self.paper.allows("SELL"):
            raise ValueError("Selling disabled in Profile")
        if row["blocked"]:
            raise ValueError(row["blocked"])
        if not qty or not limit or limit<=0:
            raise ValueError("Specify a positive quantity and limit")
        record_guardian(db,row,"Paper LIMIT requested",quantity=qty,limit=str(limit),reason=reason)
        try:
            validate_sale(row["average"],row["available"],qty,limit,D(row["price"]),grant)
        except PermissionError:
            terms = sale_terms(row["average"],qty,limit)
            state["approval"] = dict(id=str(uuid4()),created=now_ist().isoformat(),
                quantity=qty,limit=str(limit),reason=reason,**terms)
            state["status"]="Loss approval required"
            self._wallet_policy(db,row,True)
            record_guardian(db,row,state["status"],quantity=qty,limit=str(limit),net=terms["net"])
            return
        terms = self.paper.guarded_fill(db,row,qty,limit,grant)
        if not row.get("wallet"):
            state["sold"] += qty
        state.update(status=f"Paper LIMIT filled · {qty} at ₹{limit} · net ₹{terms['net']}",
                     approval=None,high=None,analysis=None)
        state["settings"]["auto"]=False
        state["settings"]["quantity"]=None
        record_guardian(db,row,"Paper LIMIT filled",quantity=qty,limit=str(limit),
                     pnl=terms["net"],fees=terms["fees"])

    def command(self,cmd):
        if cmd.action=="analyse" and not cmd.position:
            raise ValueError("Select a position")
        if cmd.action in ("analyse","all"):
            return self.analyse(cmd.position if cmd.action=="analyse" else None)
        with self.paper.transaction() as db:
            if not db.claim("guardian",cmd.key):
                return {"message":"Duplicate request ignored"}
            row = self._position(db,cmd.position)
            state = store.read(db,row["id"])
            if cmd.version!=state["version"]:
                raise ValueError("Position changed. Refresh and review")
            request = row["approval"]
            if request and cmd.action not in ("approve","reject"):
                raise ValueError("Resolve the pending loss request first")
            if cmd.action=="save":
                rules = cmd.rules
                if not rules or (rules.quantity or 0)>row["available"]:
                    raise ValueError("Check settings and available quantity")
                if rules.auto and (row["pending"] or not row["average"] or not row["available"]):
                    raise ValueError("Reconcile position and pending orders first")
                if rules.target and rules.target!=tick(rules.target):
                    raise ValueError("Target must use ₹0.05 paper ticks")
                target = self.target(row,rules)
                if rules.cutoff and target and rules.cutoff>=target:
                    raise ValueError("Cutoff must be below the target")
                state.update(settings=rules.model_dump(mode="json"),high=None,attempt=None,
                             status="Guardian rules saved",analysis=None)
                if rules.auto or row["settings"]["auto"]:
                    self._wallet_policy(db,row,rules.auto)
                record_guardian(db,row,"Rules saved",settings={k:v for k,v in state["settings"].items() if k!="reason"})
            elif cmd.action=="sell":
                self._sell(db,row,state,cmd.quantity,cmd.limit,"Manual")
            else:
                if not request or request["id"]!=str(cmd.approval):
                    raise ValueError("Approval no longer applies")
                if cmd.action=="reject":
                    state.update(approval=None,status="Loss exit rejected")
                    state["settings"]["auto"]=False
                    self._wallet_policy(db,row,False)
                    record_guardian(db,row,state["status"])
                else:
                    if not tools.recent(request["created"],self.config.approval_seconds):
                        raise ValueError("Approval expired. Reject and request a new limit")
                    record_guardian(db,row,"Loss approved",quantity=request["quantity"],limit=request["limit"])
                    self._sell(db,row,state,request["quantity"],D(request["limit"]),"Approved loss",request)
            state["version"] += 1
            store.save(db,row["id"],state)
            return {"message":state["status"]}

    @staticmethod
    def target(row,rules):
        if rules.percent:
            if not row["average"]:
                raise ValueError("No verified average price")
            return tick(D(row["average"])*(1+rules.percent/100))
        return rules.target

    @staticmethod
    def evaluate_mark(triggers, row, now, price, stop, target, version):
        return PositionMonitoringService(triggers=triggers,clock=lambda:now).evaluate(
            PositionMonitorInput(position_id=uuid5(NAMESPACE_URL,row["id"]),symbol=row["symbol"],
                confirmed_open_quantity=row["available"],average_price=D(row["average"]),
                opened_at=now,market=MarketObservation(price=price,captured_at=now,market_open=True),
                rules=MonitorRules(version=str(version),stop_loss_price=stop,target_price=target)))

    def monitor(self):
        if not self.paper.allows("SELL"):
            return
        with self.paper.transaction() as db:
            for row in self._rows(db):
                if row["blocked"] or row["approval"] or not row["settings"]["auto"]:
                    continue
                state = store.read(db,row["id"])
                rules = Rules.model_validate(state["settings"])
                price = D(row["price"])
                high = max(price,D(state["high"] or 0))
                state["high"] = str(high)
                target = self.target(row,rules)
                stop = rules.cutoff
                if rules.trail:
                    stop = max(stop or D(0),tick(high*(1-rules.trail/100),False))
                if target and stop and stop>=target:
                    stop = None
                now = now_ist()
                evaluation = self.evaluate_mark(Triggers(db),row,now,price,stop,target,state["version"])
                if evaluation.action=="EXIT_CANDIDATE" and evaluation.is_new_trigger:
                    qty = rules.quantity or row["available"]
                    limit = target if evaluation.trigger_reason=="TARGET_REACHED" else tick(price,False)
                    self._sell(db,row,state,qty,limit,evaluation.trigger_reason)
                    state["version"] += 1
                store.save(db,row["id"],state)

    def analyse(self,key=None,scheduled=False):
        if not self.paper.controls["ai_analysis"] or not self.paper.agent_enabled("guardian"):
            if scheduled:
                return
            raise ValueError("Check Profile controls and Activity > Agents")
        if not self.inference.acquire(blocking=False):
            return {"message":"Analysis already running"}
        try:
            results = []
            for row in self.view():
                if not self.paper.controls["ai_analysis"]:
                    break
                if key and key!=row["id"]:
                    continue
                interval = row["settings"]["interval"]
                previous = row["analysis"]
                if scheduled and (not interval or tools.recent(row.get("attempt"),interval*60)):
                    continue
                cached = previous and previous.get("mark")==row["price"] and previous.get("observed")==row["observed"]
                if cached and (scheduled or tools.recent(previous["at"],self.config.cache_seconds)):
                    results.append(row["symbol"]+" cached")
                    continue
                with self.paper.transaction() as db:
                    state = store.read(db,row["id"])
                    state["attempt"] = now_ist().isoformat()
                    store.save(db,row["id"],state)
                started = perf_counter()
                try:
                    if not row["average"] or not row["price"] or not row["available"]:
                        raise ValueError("Missing evidence")
                    advice = self.agent.run(tools.evidence(row,self.market))
                    advice.update(at=now_ist().isoformat(),mark=row["price"])
                except Exception as exc:
                    with self.paper.transaction() as db:
                        record_guardian(db,row,"Analysis unavailable",error=type(exc).__name__,
                                     ms=round((perf_counter()-started)*1000, 2))
                    results.append(row["symbol"]+" unavailable")
                    continue
                with self.paper.transaction() as db:
                    state = store.read(db,row["id"])
                    if state["version"]!=row["version"]:
                        record_guardian(db,row,"Analysis superseded")
                        continue
                    state["analysis"] = advice
                    store.save(db,row["id"],state)
                    record_guardian(db,row,"Analysis",report=advice,recommendation=advice["recommendation"],
                                 ms=round((perf_counter()-started)*1000, 2),
                                 input=dict(average=row["average"],price=row["price"],quantity=row["available"]),
                                 source=advice["source"],warning=advice["warning"])
                results.append(row["symbol"]+" "+advice["recommendation"])
            return {"message":", ".join(results) or "No eligible positions"}
        finally:
            self.inference.release()
