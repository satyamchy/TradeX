from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=4096)


class Login(Input):
    login: str = Field(max_length=254)
    password: str


class Password(Input):
    password: str = Field(min_length=12)

    @field_validator("password")
    @classmethod
    def check(cls, value):
        if len(value.encode()) > 72 or not value.strip():
            raise ValueError("Use up to 72 UTF-8 bytes")
        return value


class Change(Password):
    current: str


class Details(Input):
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,64}$")
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    role: Literal["OWNER","TRADER","VIEWER"]
    dashboard_id: str | None = None
    active: bool = True


class Create(Details, Password):
    pass


class Credentials(Input):
    web: bool = False
    client: str = Field(pattern=r"^[1-9][0-9]{3,19}$")
    token: str = Field(pattern=r"^[!-~]{10,4096}$")
