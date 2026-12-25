from typing import Literal
from pydantic import BaseModel, StrictBool, ConfigDict


class Controls(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: Literal["trading","ai_analysis","buying","selling"]
    enabled: StrictBool
