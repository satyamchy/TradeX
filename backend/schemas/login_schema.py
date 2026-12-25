from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Account name and password. There is no public signup."""

    username: str = Field(min_length=1)
    password: str = Field(min_length=1)
