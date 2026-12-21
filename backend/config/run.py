"""Run the local paper desk with backend/.env settings."""
import uvicorn
from app.shared.config import settings

if __name__ == "__main__":
    import socket
    with socket.socket() as probe:
        try:
            probe.bind((settings.backend_host,settings.backend_port))
        except OSError as exc:
            raise SystemExit(f"Cannot start TradeX on {settings.backend_host}:{settings.backend_port}. Stop any running backend first. {exc}") from None
    print(f"TradeX dashboard http://{settings.backend_host}:{settings.backend_port}/", flush=True)
    uvicorn.run("main:app", host=settings.backend_host, port=settings.backend_port, workers=1)
