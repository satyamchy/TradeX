from copy import deepcopy
from models import trading as t
from models.accounts import User
from models.journey import append


def current(db):
    ref = db.state(t.preferences, "name", "command")
    if not ref:
        return None
    state = db.state(t.sessions, "id", ref["id"])
    state["position"] = (
        db.state(t.positions, "journey_id", state["holding"]) if state.get("holding") else None
    )
    return state


def save(db, state, *, new=False):
    data = deepcopy(state)
    pos = data.pop("position")
    if pos:
        db.save(t.positions, "journey_id", pos["journey_id"], pos)
    data["holding"] = pos["journey_id"] if pos else None
    if new:
        db.save(t.preferences, "name", "command", {"id": state["id"], "setup": state["config"]})
        db.add(t.sessions, id=state["id"], kind=state["config"]["mode"], state=data)
        db.pending[(t.sessions.name, state["id"])] = data
    else:
        ref = (t.sessions.name, state["id"])
        if data != db.cache.get(ref):
            db.put(t.sessions, {"id": state["id"]}, kind=state["config"]["mode"], state=data)
            db.pending[ref] = data
    if not state["demo"]:
        db.save(t.preferences, "name", "daily_" + state["config"]["mode"], state["daily"])


def journal(db, state, key, stage, reason, **fields):
    append(db, key, stage, reason, **fields)
    source = fields.get("fill") or fields.get("terms") or state.get("position") or {}
    assessment = source.get("assessment")
    if assessment:
        module = {"Monitoring":"M5","Execution":"M4","Exit":"M4"}.get(stage,"M3")
        db.event("journey",None,assessment["correlation_id"],dict(module=module,action=stage,
            symbol=source.get("symbol"),journey_id=key,analysis_id=assessment["analysis_id"],reason=reason))
    note(state, stage, reason, key)


def note(state, stage, reason, key=None):
    from utils.nse_session import now_ist

    state["message"] = reason
    item = dict(at=now_ist().isoformat(), stage=stage, reason=reason, journey_id=key)
    state["log"] = [item, *state["log"][:49]]


def order(db, state, intent, status):
    db.put(t.orders, {"id": intent["id"]}, journey_id=intent["journey_id"], status=status, details=intent)
    state["orders"] = [
        dict(intent, status=status),
        *[o for o in state["orders"] if o["id"] != intent["id"]][:29],
    ]


def closed(db, pos):
    db.save(t.positions, "journey_id", pos["journey_id"], dict(pos, closed=True))


def summaries(db, offset):
    s = t.sessions.c
    query = db.query(
        t.sessions,
        s.id,
        s.created_at,
        s.state["config"],
        s.state["stats"],
        s.state["equity"],
        s.state["status"],
    ).where(s.kind.in_(["PAPER", "LIVE"]))
    return db.conn.execute(query.order_by(s.created_at.desc()).offset(offset).limit(21)).all()


def check_controls(db, state, side):
    user = db.conn.get(User, db.uid)
    if not user or not user.active or user.role not in ("TRADER", "OWNER"):
        return "Account access changed"
    row = db.settings()
    if not row.trading or not (row.buying if side == "BUY" else row.selling):
        return "Trade direction disabled in Profile"
    if side == "BUY":
        cfg = state["config"]
        if not row.ai_analysis:
            return "Analysis disabled in Profile"
        if not (db.state(t.preferences, "name", "strategies") or {}).get(cfg["strategy"], True):
            return "Strategy disabled"
        if not (db.state(t.preferences, "name", "agents") or {}).get("discovery", True):
            return "Discovery paused"
        if cfg["mode"] == "PAPER":
            wallets = [db.wallet(w) or {} for w in ("DEMO", "NSE")]
            cap = (db.state(t.preferences, "name", "limits") or {}).get("maxPositions", 2)
            if sum(bool(w.get("position")) for w in wallets) >= cap:
                return "Account open position limit"
            if any(w.get("position") and w["symbol"] in cfg["watchlist"] for w in wallets):
                return "Duplicate wallet exposure"
