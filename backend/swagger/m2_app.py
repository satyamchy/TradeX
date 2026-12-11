from fastapi import FastAPI
from modules.M2_tradingagents.router import create_router
app = FastAPI(); app.include_router(create_router())