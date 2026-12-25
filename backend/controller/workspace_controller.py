from modules.M6_activity.workspace import timeline as timeline, outcomes as outcomes
from models import trading as t


def receipt(desk,body):
    with desk.paper.transaction() as db:
        state=db.state(t.preferences,"name","inbox") or {}
        ids=[key for key in state.get("read",[]) if key!=body.id]
        if body.read:
            ids.append(body.id)
        db.save(t.preferences,"name","inbox",{"read":ids[-2000:]})
    return {"ok":True}


def preference(desk,key):
    with desk.paper.transaction() as db:
        return db.state(t.preferences,"name",key) or {}


def save_preference(desk,key,value):
    with desk.paper.transaction() as db:
        db.save(t.preferences,"name",key,value)
    return value


def strategy_settings(desk):
    return {**preference(desk,"strategies"),"atr":preference(desk,"atr"),"versions":preference(desk,"revisions")}


def strategy(desk,body):
    from uuid import uuid4
    with desk.paper.transaction() as db:
        flags=db.state(t.preferences,"name","strategies") or {}
        multipliers=db.state(t.preferences,"name","atr") or {}
        if body.atr is not None:
            from fastapi import HTTPException
            for name in ("DEMO","NSE"):
                wallet=db.wallet(name)
                if wallet.get("strategy","EMA")==body.name and (wallet["mode"]=="Running" or wallet["position"]):
                    raise HTTPException(409,"Stop this strategy and close its position before editing risk")
            multipliers[body.name]=body.atr
            db.save(t.preferences,"name","atr",multipliers)
        flags[body.name]=body.enabled
        db.save(t.preferences,"name","strategies",flags)
        rev=db.state(t.preferences,"name","revisions") or {}
        rev[body.name]=rev.get(body.name,0)+1
        db.save(t.preferences,"name","revisions",rev)
        db.event("settings",None,uuid4().hex,dict(module="M3",action="Strategy updated",
                 strategy=body.name,version=rev[body.name],enabled=body.enabled,atr=multipliers.get(body.name,1)))
    return strategy_settings(desk)


def configure_agent(desk,body):
    with desk.paper.transaction() as db:
        state=db.state(t.preferences,"name","agents") or {}
        state[body.agent]=body.enabled
        db.save(t.preferences,"name","agents",state)
    return state
