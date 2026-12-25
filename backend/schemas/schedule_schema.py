from typing import Literal
from pydantic import BaseModel, Field


class Schedule(BaseModel):
    enabled:bool=False
    profile:str=Field(default="",max_length=60)
    start:str=Field(default="09:30",pattern=r"^(0[89]|1[0-5]):[0-5][0-9]$")
    interval:Literal[0,5,15,30,60]=0


class Telegram(BaseModel):
    enabled:bool=False
    token:str=Field(default="",max_length=180,pattern=r"^([0-9]+:[A-Za-z0-9_-]+)?$")
    chat:str=Field(default="",pattern=r"^(-?[0-9]{1,24})?$")
