"""Run the local paper desk with backend/.env settings."""
import uvicorn
from app.shared.config import settings

if __name__ == "__main__":
    print(f"TradeX dashboard http://{settings.backend_host}:{settings.backend_port}/", flush=True)
    uvicorn.run("main:app", host=settings.backend_host, port=settings.backend_port, workers=1)
