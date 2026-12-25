import asyncio
from app.command import session_service
from app.trading.nse_session import is_nse_cash_session_open
from modules.M5_position_monitoring.agents.position_guardian.store import recent


async def snapshot(desk, role):
    wallets = {name: await asyncio.to_thread(desk.paper.snapshot,name) for name in ("DEMO","NSE")}
    if role == "VIEWER":
        return {"balances":{key:{k:w[k] for k in ("cash","unrealized")} for key,w in wallets.items()}}
    guardian = await asyncio.to_thread(desk.guardian.view)
    exits = await asyncio.to_thread(recent,desk.paper,desk.guardian.scope)
    return dict(command=await asyncio.to_thread(session_service.snapshot, desk),account={**desk.account,"tokenStatus":desk.auth.status() if desk.auth else None}, guardian=guardian, guardianExits=exits,
                scanner=desk.scanner.current, wallets=wallets, session=is_nse_cash_session_open())
