from pydantic import BaseModel, Field
from schemas.discovery_schema import Profile


class Saved(BaseModel):
    name:str=Field(min_length=1,max_length=60)
    config:Profile
