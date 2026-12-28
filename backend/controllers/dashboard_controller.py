import asyncio
from fastapi import Request, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import RedirectResponse
from config.auth import identity
from config.settings import cookie, origins
from controllers import trading_controller
from modules.M3_decision_engine.session import trading as session_service


# Service diagnostics. No dedicated dashboard page.
async def startup_probe():
    return {"service": "TradeX", "status": "ok"}


async def health(request: Request):
    desk = request.state.desk
    session = await asyncio.to_thread(session_service.snapshot,desk)
    return dict(ready=True,dhan=desk.account["status"],
                execution=session["config"]["mode"] if session else "PAPER")


# Dashboard and shared workspace data, including Orders, Funds and Trades.
async def snapshot(request: Request):
    return await trading_controller.snapshot(request.state.desk,request.state.user.role)


# Live updates for the workspace and restricted viewer dashboard.
async def desk_events(ws: WebSocket):
    if ws.headers.get("origin") not in origins:
        return await ws.close(code=4403)
    state = ws.app.state
    try:
        while True:
            user, _, target = await asyncio.to_thread(identity,state.db,ws.cookies.get(cookie()),ws.url.path)
            if not state.desks.ready:
                return await ws.close(code=1013)
            desk = await state.desks.get(target)
            if ws.application_state.name == "CONNECTING":
                await ws.accept()
            await ws.send_json(await trading_controller.snapshot(desk,user.role))
            await asyncio.sleep(2)
    except HTTPException as exc:
        await ws.close(code=4000+exc.status_code)
    except (WebSocketDisconnect,OSError):
        pass


# Direct Stock Scanner link redirects to the frontend hash route.
def scanner_page():
    return RedirectResponse("/#/scanner")


