from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


class Provider(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    provider:Literal["OpenAI","Groq","Gemini","Anthropic","OpenRouter","Ollama"]
    model:str=Field(pattern=r"^[A-Za-z0-9._:/-]{1,128}$")
    reviewModel:str=Field(default="",pattern=r"^[A-Za-z0-9._:/-]{0,128}$")
    key:str=Field(default="",max_length=512)
    clear:bool=False
    timeout:int=Field(default=30,ge=3,le=90)
    retries:int=Field(default=0,ge=0,le=2)
    tokens:int=Field(default=512,ge=64,le=2048)
    rate:float=Field(default=0,ge=0,le=10000)
    budget:float=Field(default=0,ge=0,le=100)
