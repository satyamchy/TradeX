"""Read-only evidence collection. No execution capability is available to inference."""
import json
import sqlite3
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path
from os import getenv

from app.trading.nse_session import IST,now_ist,is_nse_cash_session_open
from .schemas import Evidence


def amount(value):
    try:
        number = D(str(value))
        return number if number.is_finite() and number>0 else None
    except ArithmeticError:
        return None


def recent(timestamp,seconds):
    try:
        t = datetime.fromisoformat(timestamp)
        if not t.tzinfo:
            t = t.replace(tzinfo=IST)
        return 0 <= (now_ist()-t).total_seconds() <= seconds
    except (ValueError,TypeError):
        return False


def provenance(order,symbol):
    """Only an exact owner, LIVE Dhan buy order and ticker can supply an original thesis."""
    path = getenv("GUARDIAN_HISTORY_DB")
    owner = getenv("GUARDIAN_HISTORY_OWNER")
    if not order or not path or not owner:
        return {}
    try:
        from contextlib import closing
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
            found = db.execute("""SELECT d.strategy_key,d.reason_codes_json,a.result_json
              FROM execution_orders e JOIN approved_order_intents i ON i.order_intent_id=e.order_intent_id
              JOIN trade_decisions d ON i.decision_id=d.decision_id
              LEFT JOIN analysis_runs a ON a.analysis_id=d.analysis_id
              WHERE e.owner_id=? AND i.owner_id=e.owner_id AND d.owner_id=e.owner_id
              AND e.broker_order_id=? AND d.symbol=? AND e.execution_mode='LIVE'
              AND upper(e.broker) IN ('DHAN','DHANHQ') AND d.status='BUY_APPROVED' LIMIT 2""",
              (owner,str(order),symbol)).fetchall()
        if len(found)==1:
            strategy,reasons,result = found[0]
            reports = json.loads(result or "{}").get("reports",{})
            return dict(strategy=strategy,reason=", ".join(json.loads(reasons)),
                        original=str(reports.get("market",""))[:1500],news=str(reports.get("news",""))[:700],
                        sentiment=str(reports.get("social",""))[:700])
    except (sqlite3.Error,ValueError,TypeError,AttributeError):
        pass
    return {}


def broker_rows(account,scope):
    """Track overlapping holding/position views conservatively, never sum them."""
    if account.get("status")!="Connected":
        return []
    trades = (account.get("Trades") or [])+(account.get("RecentTrades") or [])
    orders = account.get("Orders")
    out = []
    for book in ("Holdings","Positions"):
        holding = book=="Holdings"
        for raw in account.get(book) or []:
            qty = int(raw.get("totalQty" if holding else "netQty") or 0)
            sid = str(raw.get("securityId") or "")
            symbol = raw.get("tradingSymbol")
            if not symbol or qty<=0 or not sid.isdigit():
                continue
            exchange = raw.get("quoteSegment") or raw.get("exchangeSegment") or raw.get("exchange")
            product = "CNC" if holding else raw.get("productType")
            cost = amount(raw.get("avgCostPrice") if holding else raw.get("costPrice") or raw.get("buyAvg"))
            mark = amount(raw.get("ltp"))
            buys = [r for r in trades if str(r.get("securityId"))==sid and r.get("tradingSymbol")==symbol
                    and r.get("transactionType")=="BUY" and r.get("exchangeTime")
                    and r.get("productType")==product and r.get("exchangeSegment")==exchange]
            latest = max(buys,key=lambda r:r["exchangeTime"],default={})
            pending = [r for r in orders or [] if r.get("transactionType")=="SELL"
                       and (str(r.get("securityId"))==sid or r.get("tradingSymbol")==symbol)
                       and r.get("orderStatus") not in ("TRADED","CANCELLED","REJECTED","EXPIRED")]
            available = min(qty,max(0,int(raw.get("availableQty") or 0))) if holding else qty
            reason = None
            if orders is None or any(account.get(k) is None for k in ("Positions","Holdings","Trades")):
                reason = "Broker reconciliation incomplete"
            elif pending:
                reason = "Pending broker sell · reconcile fills first"
            elif not holding and product=="CNC" and any(str(h.get("securityId"))==sid for h in account["Holdings"]):
                reason = "Overlapping delivery position · use Holdings"
            elif not available or not mark or not cost or exchange not in ("NSE_EQ","BSE_EQ"):
                reason = "Missing availability, equity quote or cost"
            elif not is_nse_cash_session_open() or not recent(raw.get("quotedAt"),45) or not recent(raw.get("lastTrade"),120):
                reason = "Market closed or quote stale"
            key = f"{scope}:{book}:{exchange}:{sid}:{product}"
            out.append(dict(id=key,book=book,symbol=symbol,securityId=sid,exchange=exchange,
                product=product,quantity=qty,available=available,average=str(cost) if cost else None,
                price=str(mark) if mark else None,observed=raw.get("lastTrade"),source="Dhan · paper mirror",
                purchased=latest.get("exchangeTime"),buyOrder=latest.get("orderId"),
                pending=pending,blocked=reason,quotedAt=raw.get("quotedAt"),**provenance(latest.get("orderId"),symbol)))
    return out


def paper_row(wallet,s):
    pos = s.get("position")
    if not pos or pos["side"]!="BUY":
        return None
    demo = wallet=="DEMO"
    blocked = None if demo or (recent(s.get("bar"),105) and is_nse_cash_session_open()) else "Market closed or stale bar"
    return dict(id=pos["trace"],wallet=wallet,book="Positions",source="Paper · "+wallet,
                securityId=None,exchange="Simulation" if demo else "NSE_EQ",symbol=s["symbol"],
                average=pos["entry"],quantity=pos["quantity"],available=pos["quantity"],
                price=s["mark"],purchased=pos.get("opened"),observed=s.get("bar"),strategy=pos["strategy"],
                pending=[],reason=pos.get("reason"),lossRequest=pos.get("lossRequest"),blocked=blocked)


def evidence(row,market):
    indicators = {}
    if row.get("exchange") in ("NSE_EQ","Simulation"):
        from app.desk.router import Query
        from datetime import date
        q = Query(symbol=row["symbol"])
        demo = row.get("wallet")=="DEMO"
        if demo:
            q.start,q.end = date(2026,1,5),date(2026,1,9)
        try:
            cutoff = datetime.fromisoformat(row["observed"]).replace(tzinfo=IST).timestamp()
            bars = [b for b in market.load(q)["bars"] if b["time"]+300<=cutoff]
            if len(bars)>=21 and cutoff-bars[-1]["time"]<=900:
                b = bars[-1]
                indicators = {k:b.get(k) for k in ("fast","slow","rsi","vwap","atr","volume","avgVolume",
                                                      "support","resistance","open","high","low","close")}
        except Exception:
            pass
    return Evidence(symbol=row["symbol"],average=row["average"],price=row["price"],
        quantity=row["available"] or row["quantity"],timestamp=row["observed"] or "Unverified",
        reason=row["settings"]["reason"] or row.get("reason") or "Unknown",
        strategy=row.get("strategy"),original=row.get("original"),news=row.get("news"),
        sentiment=row.get("sentiment"),indicators=indicators)

