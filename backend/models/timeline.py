from collections import defaultdict
from datetime import datetime, timedelta, time, timezone
from sqlalchemy import or_, select
from models import trading as t
from utils.nse_session import IST


def timeline_rows(db, scope, symbol, trace, offset, limit, day, inbox):
    combined=db.query(t.events).union_all(db.query(t.research_events)).subquery()
    e=combined.c
    q=select(combined).where(or_(e.source.notin_(("guardian","broker")),~e.position_ref.contains(":"),
                                     e.position_ref.startswith(scope+":")))
    if inbox:
        q=q.where(e.source!="market",e.action.notin_(("NO_TRADE","Screen rejected","AI connection test")))
    if day:
        start=datetime.combine(day,time.min,IST).astimezone(timezone.utc)
        q=q.where(e.created_at>=start,e.created_at<start+timedelta(days=1))
    if symbol:
        q=q.where(e.symbol==symbol)
    if trace:
        links=t.journeys.c
        link_query=db.query(t.journeys)
        if symbol:
            link_query=link_query.where(links.symbol==symbol)
        parent=db.conn.scalar(link_query.with_only_columns(links.parent).where(links.child==trace))
        if parent:
            q=q.where(e.position_ref.in_([trace,parent]))
        else:
            children=link_query.with_only_columns(links.child).where(links.parent==trace)
            q=q.where(or_(e.position_ref==trace,e.position_ref.in_(children)))
    records=db.conn.execute(q.order_by(e.created_at.desc(),e.id.desc()).offset(offset).limit(limit)).mappings()
    return records


def outcome_rows(db):
    e,l,r=t.events.c,t.journeys.c,t.research_events.c
    exits=db.query(t.events).where(e.source=="paper",e.pnl.is_not(None)).order_by(e.created_at.desc()).limit(500)
    records=db.conn.execute(exits).mappings().all()
    traces={item.position_ref for item in records}
    if not traces:
        return [], {}, {}, {}
    parents={row.child:row.parent for row in db.conn.execute(db.query(t.journeys).where(l.child.in_(traces))).mappings()}
    entries={row.position_ref:row.created_at for row in db.conn.execute(db.query(t.events).where(
        e.position_ref.in_(traces),e.source=="paper",e.action.in_(["FILLED · BUY","FILLED · SELL"]))).mappings()}
    observations=defaultdict(list)
    if parents:
        q=db.query(t.research_events).where(r.position_ref.in_(list(parents.values())),
             r.source.in_(["ai","research","discovery","market"])).order_by(r.created_at.desc())
        for row in db.conn.execute(q).mappings():
            observations[row.position_ref,row.symbol].append(row)
    return records, parents, entries, observations
