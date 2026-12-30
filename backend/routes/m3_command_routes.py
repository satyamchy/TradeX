import logging
from fastapi import APIRouter, HTTPException
from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from controllers import m3_command_controller


class CommandRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def run(request):
            try:
                return await handle(request)
            except (HTTPException, RequestValidationError):
                raise
            except (ValueError, PermissionError) as exc:
                raise HTTPException(409, str(exc) or "Action unavailable") from None
            except Exception as exc:
                logging.error(
                    "command_failed", extra={"path": request.url.path, "error": type(exc).__name__}
                )
                raise HTTPException(503, "Command unavailable. Check data and session status.") from None

        return run


router = APIRouter(prefix="/api/v1", route_class=CommandRoute)
router.get("/command/paper-log")(m3_command_controller.paper_log)
router.post("/command/advance")(m3_command_controller.advance)
router.post("/command")(m3_command_controller.command)
router.post("/command/backtest")(m3_command_controller.backtest)
router.get("/journeys")(m3_command_controller.history)
router.get("/command/sessions")(m3_command_controller.sessions)
